"""
platform_manager.py — Claude/OpenAI/Groq/Gemini/Ollama failover
Carga .env automáticamente · Hasta 8 cuentas por plataforma
"""
import os
import json
import time
import logging
import urllib.request
import urllib.error
import urllib.parse
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

def _load_env():
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip())

_load_env()


class PlatformManager:
    PROVIDERS = ["anthropic", "openai", "groq", "gemini", "ollama"]

    # Circuit breaker: tras N fallos consecutivos → OPEN por RECOVERY_SECS
    CB_FAIL_THRESHOLD = 3
    CB_RECOVERY_SECS  = 600  # 10 min — long enough for full generation runs

    def __init__(self):
        self.cooldowns: dict = {}
        self._accounts = self._discover_accounts()
        self._current_index: dict = {p: 0 for p in self.PROVIDERS}
        self._token_count: dict = {p: 0 for p in self.PROVIDERS}
        self._cb_failures: dict  = {p: 0   for p in self.PROVIDERS}
        self._cb_open_until: dict = {p: 0.0 for p in self.PROVIDERS}

    def _discover_accounts(self) -> dict:
        accounts = {p: [] for p in self.PROVIDERS}

        mapping = {
            "anthropic": ("ANTHROPIC_API_KEY", 8),
            "openai": ("OPENAI_API_KEY", 8),
            "groq": ("GROQ_API_KEY", 8),
            "gemini": ("GEMINI_API_KEY", 4),
        }

        for provider, (base_key, max_n) in mapping.items():
            # Primary key
            if v := os.getenv(base_key):
                accounts[provider].append({"key": v, "requests_today": 0, "errors": 0})
            # Additional keys
            for i in range(2, max_n + 1):
                if v := os.getenv(f"{base_key}_{i}"):
                    accounts[provider].append({"key": v, "requests_today": 0, "errors": 0})

        # Ollama — no API key needed, auto-detect best installed model
        ollama_url = os.getenv("OLLAMA_URL", "http://localhost:11434")
        ollama_model = os.getenv("OLLAMA_MODEL", "")
        if not ollama_model:
            ollama_model = self._detect_ollama_model(ollama_url)
        accounts["ollama"].append({"url": ollama_url, "model": ollama_model, "errors": 0})

        return accounts

    def available_providers(self) -> list:
        result = []
        for p in self.PROVIDERS:
            if self._accounts[p] and p != "ollama":
                result.append(p)
            elif p == "ollama" and self._is_ollama_running():
                result.append(p)
        return result

    def has_any_provider(self) -> bool:
        return bool(self.available_providers())

    def status(self) -> dict:
        result = {}
        for p in self.PROVIDERS:
            accts = self._accounts[p]
            in_cooldown = p in self.cooldowns and time.time() < self.cooldowns[p]
            result[p] = {
                "accounts": len(accts),
                "available": bool(accts),
                "in_cooldown": in_cooldown,
                "tokens_used": self._token_count.get(p, 0),
                "cooldown_until": self.cooldowns.get(p, 0),
            }
        return result

    def _detect_ollama_model(self, ollama_url: str) -> str:
        """Auto-detect the best installed Ollama model for code generation."""
        # Preference order: coding models first, then general, skip embedding models
        PREFER = [
            "qwen2.5-coder", "codellama", "deepseek-coder", "starcoder",
            "qwen2.5", "llama3", "llama2", "mistral", "phi4", "phi3",
            "gemma", "deepseek",
        ]
        SKIP = ["embed", "nomic", "all-minilm"]
        fallback = "qwen2.5-coder:7b"
        try:
            req = urllib.request.Request(f"{ollama_url}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=3) as resp:
                body = json.loads(resp.read())
            models = [m["name"] for m in body.get("models", [])]
            # Filter out embedding models
            models = [m for m in models if not any(s in m.lower() for s in SKIP)]
            if not models:
                return fallback
            # Pick by preference order
            for pref in PREFER:
                for m in models:
                    if pref in m.lower():
                        logger.info(f"[Ollama] Auto-detected model: {m}")
                        return m
            # If no preferred match, use the first non-embedding model
            logger.info(f"[Ollama] Using first available model: {models[0]}")
            return models[0]
        except Exception:
            return fallback

    def _is_ollama_running(self) -> bool:
        url = os.getenv("OLLAMA_URL", "http://localhost:11434")
        try:
            req = urllib.request.Request(f"{url}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=2):
                return True
        except Exception:
            return False

    def _next_account(self, provider: str) -> Optional[dict]:
        accounts = self._accounts[provider]
        if not accounts:
            return None
        # Find one that's not in error state
        for _ in range(len(accounts)):
            idx = self._current_index[provider] % len(accounts)
            acct = accounts[idx]
            self._current_index[provider] = (idx + 1) % len(accounts)
            if acct.get("errors", 0) < 3:
                return acct
        # All have errors, reset and try anyway
        for a in accounts:
            a["errors"] = 0
        return accounts[0]

    def call(self, messages: list, system: str = "", model_hint: str = "default",
             max_tokens: int = 4096, temperature: float = 0.7) -> dict:
        """
        Calls the best available provider with failover.
        Returns: {"content": str, "tokens": int, "provider": str, "model": str}
        """
        priority = self._build_priority(model_hint)

        for provider in priority:
            # Circuit breaker check — but never skip ollama (local, always available)
            if provider != "ollama" and self._cb_is_open(provider):
                logger.warning(f"[CB] {provider} en estado OPEN — saltando")
                continue
            # Check cooldown — but never skip ollama
            if provider != "ollama" and provider in self.cooldowns and time.time() < self.cooldowns[provider]:
                logger.debug(f"[{provider}] in cooldown, skipping")
                continue

            try:
                result = self._call_provider(provider, messages, system, max_tokens, temperature)
                if result:
                    self._cb_record_success(provider)
                    self._token_count[provider] = self._token_count.get(provider, 0) + result.get("tokens", 0)
                    return result
            except Exception as e:
                logger.warning(f"[{provider}] failed: {e}")
                acct = self._next_account(provider)
                if acct:
                    acct["errors"] = acct.get("errors", 0) + 1
                self._cb_record_failure(provider)
                self.cooldowns[provider] = time.time() + 30
                continue

        raise RuntimeError("All providers failed or unavailable. Check your .env file.")


    # ── Circuit Breaker ─────────────────────────────────────────────────────

    def _cb_is_open(self, provider: str) -> bool:
        """True si el circuit breaker está OPEN (proveedor bloqueado temporalmente)."""
        if time.time() < self._cb_open_until.get(provider, 0):
            return True
        # Si el tiempo pasó, resetear a CLOSED
        if self._cb_open_until.get(provider, 0) > 0:
            self._cb_open_until[provider] = 0.0
            self._cb_failures[provider] = 0
            logger.info(f"[CB] {provider} vuelve a CLOSED")
        return False

    def _cb_record_failure(self, provider: str) -> None:
        """Registra un fallo. Si supera el umbral, abre el circuit breaker."""
        self._cb_failures[provider] = self._cb_failures.get(provider, 0) + 1
        if self._cb_failures[provider] >= self.CB_FAIL_THRESHOLD:
            self._cb_open_until[provider] = time.time() + self.CB_RECOVERY_SECS
            logger.warning(
                f"[CB] {provider} → OPEN por {self.CB_RECOVERY_SECS}s "                f"({self._cb_failures[provider]} fallos consecutivos)"
            )

    def _cb_record_success(self, provider: str) -> None:
        """Resetea el contador de fallos tras un éxito."""
        if self._cb_failures.get(provider, 0) > 0:
            self._cb_failures[provider] = 0

    def reset_cooldowns(self):
        """Reset all cooldowns and circuit breakers. Call before critical phases."""
        self.cooldowns.clear()
        for p in self.PROVIDERS:
            self._cb_failures[p] = 0
            self._cb_open_until[p] = 0.0
        # Also reset error counters on all accounts
        for p in self.PROVIDERS:
            for acct in self._accounts[p]:
                acct["errors"] = 0
        logger.info("[PM] All cooldowns and circuit breakers reset")

    def cb_status(self) -> dict:
        """Estado del circuit breaker para el dashboard."""
        now = time.time()
        return {
            p: {
                "state": "OPEN" if now < self._cb_open_until.get(p, 0) else "CLOSED",
                "failures": self._cb_failures.get(p, 0),
                "recovers_in": max(0, int(self._cb_open_until.get(p, 0) - now)),
            }
            for p in self.PROVIDERS
        }

    def _build_priority(self, hint: str) -> list:
        """Build provider priority list based on hint."""
        available = self.available_providers()
        if not available:
            return []

        if hint == "fast":
            preferred = ["groq", "gemini", "anthropic", "openai", "ollama"]
        elif hint == "quality":
            preferred = ["anthropic", "openai", "gemini", "groq", "ollama"]
        elif hint == "free":
            preferred = ["groq", "gemini", "ollama", "anthropic", "openai"]
        else:  # default — free first, quality fallback
            preferred = ["groq", "gemini", "anthropic", "openai", "ollama"]

        return [p for p in preferred if p in available]

    def _call_provider(self, provider: str, messages: list, system: str,
                       max_tokens: int, temperature: float) -> Optional[dict]:
        if provider == "anthropic":
            return self._call_anthropic(messages, system, max_tokens, temperature)
        elif provider == "openai":
            return self._call_openai_compat(
                messages, system, max_tokens, temperature,
                base_url="https://api.openai.com/v1",
                model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                provider="openai"
            )
        elif provider == "groq":
            return self._call_openai_compat(
                messages, system, max_tokens, temperature,
                base_url="https://api.groq.com/openai/v1",
                model=os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
                provider="groq"
            )
        elif provider == "gemini":
            return self._call_gemini(messages, system, max_tokens, temperature)
        elif provider == "ollama":
            return self._call_ollama(messages, system, max_tokens, temperature)
        return None

    def _call_anthropic(self, messages, system, max_tokens, temperature) -> dict:
        acct = self._next_account("anthropic")
        if not acct:
            raise ValueError("No Anthropic account")

        model = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")
        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": messages,
        }
        if system:
            payload["system"] = system

        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            "https://api.anthropic.com/v1/messages",
            data=data,
            headers={
                "Content-Type": "application/json",
                "x-api-key": acct["key"],
                "anthropic-version": "2023-06-01",
            }
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read())

        content = body["content"][0]["text"]
        tokens = body.get("usage", {}).get("input_tokens", 0) + body.get("usage", {}).get("output_tokens", 0)
        acct["requests_today"] = acct.get("requests_today", 0) + 1
        return {"content": content, "tokens": tokens, "provider": "anthropic", "model": model}

    def _call_openai_compat(self, messages, system, max_tokens, temperature,
                            base_url, model, provider) -> dict:
        acct = self._next_account(provider)
        if not acct:
            raise ValueError(f"No {provider} account")

        all_messages = []
        if system:
            all_messages.append({"role": "system", "content": system})
        all_messages.extend(messages)

        payload = {
            "model": model,
            "messages": all_messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            f"{base_url}/chat/completions",
            data=data,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {acct['key']}",
            }
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read())

        content = body["choices"][0]["message"]["content"]
        usage = body.get("usage", {})
        tokens = usage.get("prompt_tokens", 0) + usage.get("completion_tokens", 0)
        acct["requests_today"] = acct.get("requests_today", 0) + 1
        return {"content": content, "tokens": tokens, "provider": provider, "model": model}

    def _call_gemini(self, messages, system, max_tokens, temperature) -> dict:
        acct = self._next_account("gemini")
        if not acct:
            raise ValueError("No Gemini account")

        model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        # Convert messages to Gemini format
        parts = []
        if system:
            parts.append({"text": system + "\n\n"})
        for m in messages:
            parts.append({"text": m["content"]})

        payload = {
            "contents": [{"parts": parts}],
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "temperature": temperature,
            }
        }
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={acct['key']}"
        data = json.dumps(payload).encode()
        req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read())

        content = body["candidates"][0]["content"]["parts"][0]["text"]
        meta = body.get("usageMetadata", {})
        tokens = meta.get("promptTokenCount", 0) + meta.get("candidatesTokenCount", 0)
        acct["requests_today"] = acct.get("requests_today", 0) + 1
        return {"content": content, "tokens": tokens, "provider": "gemini", "model": model}

    def _call_ollama(self, messages, system, max_tokens, temperature) -> dict:
        acct = self._accounts["ollama"][0]
        url = acct["url"]
        model = acct["model"]

        all_messages = []
        if system:
            all_messages.append({"role": "system", "content": system})
        all_messages.extend(messages)

        payload = {
            "model": model,
            "messages": all_messages,
            "stream": False,
            "options": {"num_predict": max_tokens, "temperature": temperature},
        }
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            f"{url}/api/chat",
            data=data,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=300) as resp:
            body = json.loads(resp.read())

        content = body["message"]["content"]
        tokens = body.get("prompt_eval_count", 0) + body.get("eval_count", 0)
        return {"content": content, "tokens": tokens, "provider": "ollama", "model": model}
