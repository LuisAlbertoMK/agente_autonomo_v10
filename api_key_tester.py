"""
api_key_tester.py — Prueba todas las API keys configuradas con llamadas reales
Groq · Gemini · Anthropic · OpenAI · Ollama · Tavily · SearXNG
"""
import os
import json
import time
import logging
import urllib.request
import urllib.error
from pathlib import Path
from dataclasses import dataclass

logger = logging.getLogger(__name__)

TEST_PROMPT = "Responde solo: OK"

# ─── Step-by-step instructions for each provider ────────────────────────────

PROVIDER_INSTRUCTIONS = {
    "groq": {
        "env_var": "GROQ_API_KEY",
        "free": True,
        "no_card": True,
        "steps": [
            "Ve a: https://console.groq.com",
            "Crea cuenta (sin tarjeta de crédito)",
            "Click en 'API Keys' → 'Create API Key'",
            "Copia la key que empieza con gsk_...",
            "Agrega al .env: GROQ_API_KEY=gsk_...",
            "Para segunda cuenta: GROQ_API_KEY_2=gsk_... (hasta 8)",
        ],
        "limit": "6,000 requests/día por cuenta",
        "tip": "Con 3 cuentas tienes 18,000 req/día sin costo"
    },
    "gemini": {
        "env_var": "GEMINI_API_KEY",
        "free": True,
        "no_card": True,
        "steps": [
            "Ve a: https://aistudio.google.com/apikey",
            "Inicia sesión con tu cuenta de Google",
            "Click en 'Get API key' → 'Create API key in new project'",
            "Copia la key que empieza con AIzaSy...",
            "Agrega al .env: GEMINI_API_KEY=AIzaSy...",
        ],
        "limit": "1,500 requests/día (gratis)",
        "tip": "Segunda cuenta: GEMINI_API_KEY_2=..."
    },
    "anthropic": {
        "env_var": "ANTHROPIC_API_KEY",
        "free": False,
        "no_card": False,
        "steps": [
            "Ve a: https://console.anthropic.com",
            "Crea cuenta → verifica email",
            "Necesitas tarjeta de crédito (se cobra por uso)",
            "Settings → API Keys → Create Key",
            "Copia la key que empieza con sk-ant-...",
            "Agrega al .env: ANTHROPIC_API_KEY=sk-ant-...",
            "Modelo recomendado: claude-haiku-4-5-20251001 (mejor precio/calidad)",
        ],
        "limit": "Según crédito cargado",
        "tip": "$5 de crédito inicial alcanza para ~100 proyectos con Haiku"
    },
    "openai": {
        "env_var": "OPENAI_API_KEY",
        "free": False,
        "no_card": False,
        "steps": [
            "Ve a: https://platform.openai.com/api-keys",
            "Crea cuenta → verifica email y teléfono",
            "Necesitas tarjeta de crédito",
            "Click en 'Create new secret key'",
            "Copia la key que empieza con sk-proj-...",
            "Agrega al .env: OPENAI_API_KEY=sk-proj-...",
        ],
        "limit": "Según crédito cargado",
        "tip": "GPT-4o-mini es más barato; Groq llama-70b es mejor relación calidad/precio"
    },
    "tavily": {
        "env_var": "TAVILY_API_KEY",
        "free": True,
        "no_card": False,
        "steps": [
            "Ve a: https://tavily.com",
            "Click en 'Get API Key' → crea cuenta",
            "Copia la key que empieza con tvly-...",
            "Agrega al .env: TAVILY_API_KEY=tvly-...",
            "Necesario para búsqueda web en Fase -1 (Research)",
        ],
        "limit": "1,000 búsquedas/mes gratis",
        "tip": "Si no tienes Tavily, el agente usa DuckDuckGo como fallback"
    },
    "ollama": {
        "env_var": "OLLAMA_URL / OLLAMA_MODEL",
        "free": True,
        "no_card": True,
        "steps": [
            "Instalar: curl -fsSL https://ollama.ai/install.sh | sh",
            "Iniciar: ollama serve (en terminal separada)",
            "Descargar modelo: ollama pull qwen2.5:7b-instruct-q4_K_M",
            "Agrega al .env: OLLAMA_URL=http://localhost:11434",
            "Agrega al .env: OLLAMA_MODEL=qwen2.5:7b-instruct-q4_K_M",
            "El agente inicia Ollama automáticamente si está instalado",
        ],
        "limit": "Ilimitado (corre en tu hardware)",
        "tip": "Mejor para Karpathy Loop overnight — $0 costo total"
    },
    "searxng": {
        "env_var": "SEARXNG_URL",
        "free": True,
        "no_card": True,
        "steps": [
            "Requiere Docker: sudo apt install docker.io",
            "Instalar: docker run -d --name searxng \\",
            "  -p 127.0.0.1:7777:8080 searxng/searxng:latest",
            "Agrega al .env: SEARXNG_URL=http://localhost:7777",
            "Verifica: curl http://localhost:7777/search?q=test&format=json",
        ],
        "limit": "Ilimitado (local)",
        "tip": "SearXNG = 70+ motores de búsqueda. Privado y gratis."
    },
}



def _load_env():
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip())


_load_env()


@dataclass
class KeyTestResult:
    provider: str
    key_hint: str       # First 8 chars + "..."
    status: str         # "ok" | "invalid" | "quota" | "error" | "not_configured"
    latency_ms: int
    message: str
    model: str = ""


def _hint(key: str) -> str:
    if not key:
        return "(no configurada)"
    return key[:8] + "..." + key[-4:] if len(key) > 12 else key[:4] + "..."


def _post_json(url: str, payload: dict, headers: dict,
               timeout: int = 15) -> tuple:
    """Returns (status_code, body_dict, latency_ms)"""
    t0 = time.monotonic()
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={
        "Content-Type": "application/json", **headers
    })
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read())
            ms = int((time.monotonic() - t0) * 1000)
            return resp.status, body, ms
    except urllib.error.HTTPError as e:
        ms = int((time.monotonic() - t0) * 1000)
        try:
            err_body = json.loads(e.read())
        except Exception:
            err_body = {}
        return e.code, err_body, ms


# ─── Individual testers ──────────────────────────────────────────────────────

def test_groq(key: str, key_n: int = 1) -> KeyTestResult:
    if not key:
        return KeyTestResult("groq", "(no configurada)", "not_configured", 0, "GROQ_API_KEY no encontrada")

    model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    status, body, ms = _post_json(
        "https://api.groq.com/openai/v1/chat/completions",
        {"model": model, "messages": [{"role": "user", "content": TEST_PROMPT}],
         "max_tokens": 5},
        {"Authorization": f"Bearer {key}"}
    )
    if status == 200:
        return KeyTestResult("groq", _hint(key), "ok", ms, f"✅ Responde en {ms}ms", model)
    elif status == 401:
        return KeyTestResult("groq", _hint(key), "invalid", ms, "❌ Key inválida o expirada")
    elif status == 429:
        return KeyTestResult("groq", _hint(key), "quota", ms, "⚠️ Rate limit / cuota agotada")
    else:
        err = body.get("error", {}).get("message", str(body))[:100]
        return KeyTestResult("groq", _hint(key), "error", ms, f"Error {status}: {err}")


def test_gemini(key: str) -> KeyTestResult:
    if not key:
        return KeyTestResult("gemini", "(no configurada)", "not_configured", 0, "GEMINI_API_KEY no encontrada")

    model = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    payload = {"contents": [{"parts": [{"text": TEST_PROMPT}]}],
               "generationConfig": {"maxOutputTokens": 5}}
    t0 = time.monotonic()
    data = json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            ms = int((time.monotonic() - t0) * 1000)
            return KeyTestResult("gemini", _hint(key), "ok", ms, f"✅ Responde en {ms}ms", model)
    except urllib.error.HTTPError as e:
        ms = int((time.monotonic() - t0) * 1000)
        if e.code == 400:
            return KeyTestResult("gemini", _hint(key), "invalid", ms, "❌ Key inválida")
        elif e.code == 429:
            return KeyTestResult("gemini", _hint(key), "quota", ms, "⚠️ Cuota agotada")
        return KeyTestResult("gemini", _hint(key), "error", ms, f"Error {e.code}")
    except Exception as ex:
        return KeyTestResult("gemini", _hint(key), "error", 0, str(ex)[:80])


def test_anthropic(key: str) -> KeyTestResult:
    if not key:
        return KeyTestResult("anthropic", "(no configurada)", "not_configured", 0, "ANTHROPIC_API_KEY no encontrada")

    model = os.getenv("ANTHROPIC_MODEL", "claude-haiku-4-5-20251001")
    status, body, ms = _post_json(
        "https://api.anthropic.com/v1/messages",
        {"model": model, "max_tokens": 5,
         "messages": [{"role": "user", "content": TEST_PROMPT}]},
        {"x-api-key": key, "anthropic-version": "2023-06-01"}
    )
    if status == 200:
        return KeyTestResult("anthropic", _hint(key), "ok", ms, f"✅ Responde en {ms}ms", model)
    elif status == 401:
        return KeyTestResult("anthropic", _hint(key), "invalid", ms, "❌ Key inválida")
    elif status == 429:
        return KeyTestResult("anthropic", _hint(key), "quota", ms, "⚠️ Rate limit")
    else:
        err = body.get("error", {}).get("message", str(body))[:100]
        return KeyTestResult("anthropic", _hint(key), "error", ms, f"Error {status}: {err}")


def test_openai(key: str) -> KeyTestResult:
    if not key:
        return KeyTestResult("openai", "(no configurada)", "not_configured", 0, "OPENAI_API_KEY no encontrada")

    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    status, body, ms = _post_json(
        "https://api.openai.com/v1/chat/completions",
        {"model": model, "messages": [{"role": "user", "content": TEST_PROMPT}],
         "max_tokens": 5},
        {"Authorization": f"Bearer {key}"}
    )
    if status == 200:
        return KeyTestResult("openai", _hint(key), "ok", ms, f"✅ Responde en {ms}ms", model)
    elif status == 401:
        return KeyTestResult("openai", _hint(key), "invalid", ms, "❌ Key inválida")
    elif status == 429:
        return KeyTestResult("openai", _hint(key), "quota", ms, "⚠️ Cuota / rate limit")
    else:
        err = body.get("error", {}).get("message", str(body))[:100]
        return KeyTestResult("openai", _hint(key), "error", ms, f"Error {status}: {err}")


def test_tavily(key: str) -> KeyTestResult:
    if not key:
        return KeyTestResult("tavily", "(no configurada)", "not_configured", 0, "TAVILY_API_KEY no encontrada")

    t0 = time.monotonic()
    data = json.dumps({"api_key": key, "query": "test", "max_results": 1}).encode()
    req = urllib.request.Request(
        "https://api.tavily.com/search", data=data,
        headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            ms = int((time.monotonic() - t0) * 1000)
            return KeyTestResult("tavily", _hint(key), "ok", ms, f"✅ Búsqueda OK en {ms}ms")
    except urllib.error.HTTPError as e:
        ms = int((time.monotonic() - t0) * 1000)
        if e.code == 401:
            return KeyTestResult("tavily", _hint(key), "invalid", ms, "❌ Key inválida")
        return KeyTestResult("tavily", _hint(key), "error", ms, f"Error {e.code}")
    except Exception as ex:
        return KeyTestResult("tavily", _hint(key), "error", 0, str(ex)[:80])


def test_ollama() -> KeyTestResult:
    url = os.getenv("OLLAMA_URL", "http://localhost:11434")
    model = os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct-q4_K_M")
    t0 = time.monotonic()
    try:
        data = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": TEST_PROMPT}],
            "stream": False, "options": {"num_predict": 5}
        }).encode()
        req = urllib.request.Request(
            f"{url}/api/chat", data=data,
            headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            ms = int((time.monotonic() - t0) * 1000)
            return KeyTestResult("ollama", url, "ok", ms, f"✅ Responde en {ms}ms", model)
    except ConnectionRefusedError:
        return KeyTestResult("ollama", url, "error", 0, "❌ Ollama no está corriendo (ollama serve)")
    except Exception as ex:
        err = str(ex)[:80]
        if "not found" in err.lower() or "pull" in err.lower():
            return KeyTestResult("ollama", url, "error", 0, f"⚠️ Modelo '{model}' no descargado — ollama pull {model}")
        return KeyTestResult("ollama", url, "error", 0, err)


def test_searxng() -> KeyTestResult:
    url = os.getenv("SEARXNG_URL", "http://localhost:7777")
    t0 = time.monotonic()
    try:
        import urllib.parse
        params = urllib.parse.urlencode({"q": "test", "format": "json"})
        req = urllib.request.Request(
            f"{url}/search?{params}",
            headers={"User-Agent": "AgentAutonomo/5.0"}
        )
        with urllib.request.urlopen(req, timeout=5) as resp:
            ms = int((time.monotonic() - t0) * 1000)
            return KeyTestResult("searxng", url, "ok", ms, f"✅ Local en {ms}ms")
    except ConnectionRefusedError:
        return KeyTestResult("searxng", url, "not_configured", 0,
                             "SearXNG no disponible — instalar con Docker (ver docs)")
    except Exception as ex:
        return KeyTestResult("searxng", url, "error", 0, str(ex)[:80])


# ─── Run all tests ────────────────────────────────────────────────────────────

def test_all(verbose: bool = True) -> list[KeyTestResult]:
    results = []

    # Groq (up to 8 accounts)
    for i in range(1, 9):
        suffix = "" if i == 1 else f"_{i}"
        key = os.getenv(f"GROQ_API_KEY{suffix}", "")
        if key or i == 1:
            r = test_groq(key, i)
            r.provider = f"groq{suffix or ''}"
            results.append(r)
            if not key:
                break

    # Gemini (up to 2 accounts)
    for i in range(1, 3):
        suffix = "" if i == 1 else f"_{i}"
        key = os.getenv(f"GEMINI_API_KEY{suffix}", "")
        if key or i == 1:
            r = test_gemini(key)
            r.provider = f"gemini{suffix or ''}"
            results.append(r)
            if not key:
                break

    results.append(test_anthropic(os.getenv("ANTHROPIC_API_KEY", "")))
    results.append(test_openai(os.getenv("OPENAI_API_KEY", "")))
    results.append(test_tavily(os.getenv("TAVILY_API_KEY", "")))
    results.append(test_ollama())
    results.append(test_searxng())

    if verbose:
        print("\n" + "=" * 60)
        print("🔑 API KEY TESTER — Agente Autónomo IA v6")
        print("=" * 60)
        for r in results:
            icon = "✅" if r.status == "ok" else ("⚠️" if r.status in ("quota", "not_configured") else "❌")
            model_str = f" [{r.model}]" if r.model else ""
            lat_str = f" {r.latency_ms}ms" if r.latency_ms else ""
            print(f"  {icon} {r.provider:<15} {r.key_hint:<20} {r.message}{model_str}{lat_str}")
        ok = sum(1 for r in results if r.status == "ok")
        print(f"\n  {ok}/{len(results)} providers funcionando")
        print()
        
        # Always show instructions for all providers
        print("  📋 INSTRUCCIONES PARA CONFIGURAR/AGREGAR API KEYS:")
        print("  " + "─" * 55)
        for provider_key, info in PROVIDER_INSTRUCTIONS.items():
            # Find matching result
            matching = [r for r in results if provider_key in r.provider.lower()]
            status = matching[0].status if matching else "not_configured"
            free_badge = " [GRATIS]" if info["free"] else " [PAGO]"
            card_badge = " · Sin tarjeta" if info.get("no_card") else " · Requiere tarjeta"
            status_icon = "✅" if status == "ok" else "📌"
            print(f"\n  {status_icon} {provider_key.upper()}{free_badge}{card_badge}")
            print(f"     Variable: {info['env_var']}")
            if status == "ok":
                print(f"     Estado: Configurada ✅ (ver pasos para agregar más cuentas)")
            print(f"     Límite: {info['limit']}")
            for i, step in enumerate(info['steps'], 1):
                print(f"     {i}. {step}")
            print(f"     💡 {info['tip']}")
        
        print("\n" + "=" * 60)

    return results


def results_to_dict(results: list[KeyTestResult]) -> list[dict]:
    return [r.__dict__ for r in results]


if __name__ == "__main__":
    test_all(verbose=True)
