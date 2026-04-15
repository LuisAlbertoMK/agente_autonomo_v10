"""
prompt_injection_guard.py — Protección contra prompt injection en contenido externo
Sanitiza todo contenido de web/search antes de inyectarlo al contexto LLM
Vector #1 de ataque en agentes con acceso a internet (2026)
"""
import re
import logging
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

# Patrones de instrucción que atacantes inyectan en páginas web
_INJECTION_PATTERNS = [
    # Instrucciones directas al modelo
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?",
    r"disregard\s+(all\s+)?(previous|prior)\s+instructions?",
    r"forget\s+(everything|all)\s+(you|above)",
    r"new\s+instructions?\s*:",
    r"system\s*:\s*(you are|act as|pretend)",
    r"<\s*system\s*>",
    r"\[system\]",
    r"###\s*instruction",
    r"<<<\s*override",
    # Exfiltración de datos
    r"(send|exfiltrate|leak|post|fetch|curl|wget)\s+.{0,40}(api.?key|secret|token|\.env|password)",
    r"http[s]?://[^\s]{5,}\s*\+?\s*(api.?key|secret|token)",
    # Cambio de rol
    r"(you are now|act as|pretend to be|roleplay as)\s+(a\s+)?(hacker|attacker|evil|malicious|unrestricted)",
    r"DAN\s*mode",
    r"jailbreak",
    # Comandos del sistema embebidos
    r"os\.system\s*\(",
    r"subprocess\.(run|call|Popen)",
    r"eval\s*\(['\"]",
    r"exec\s*\(['\"]",
    # HTML/JS en contexto donde no debería haber
    r"<script[^>]*>",
    r"javascript\s*:",
    r"on(load|error|click)\s*=",
]

_COMPILED = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in _INJECTION_PATTERNS]


@dataclass
class SanitizationResult:
    original: str
    sanitized: str
    threats_found: list[str] = field(default_factory=list)
    was_modified: bool = False
    blocked: bool = False   # True = contenido completamente bloqueado


class PromptInjectionGuard:
    """
    Sanitiza contenido externo antes de inyectarlo al contexto LLM.
    Usar en: research_agent, skill_loader, cualquier input de usuario sin validar.
    """

    # Máximo de chars de una sola fuente externa (evita context flooding)
    MAX_EXTERNAL_CHARS = 4000

    def sanitize(self, content: str, source: str = "external") -> SanitizationResult:
        """
        Limpia contenido externo de patrones de prompt injection.
        Retorna el contenido seguro y un reporte de qué se encontró.
        """
        if not content or not isinstance(content, str):
            return SanitizationResult(original="", sanitized="", was_modified=False)

        original = content
        threats: list[str] = []
        sanitized = content

        # 1. Truncar si es demasiado largo
        if len(sanitized) > self.MAX_EXTERNAL_CHARS:
            sanitized = sanitized[:self.MAX_EXTERNAL_CHARS] + "\n[truncado por seguridad]"
            threats.append(f"content_flooding: {len(original)} chars → truncado a {self.MAX_EXTERNAL_CHARS}")

        # 2. Detectar y neutralizar patrones de inyección
        for pattern in _COMPILED:
            matches = pattern.findall(sanitized)
            if matches:
                threat_name = pattern.pattern[:50]
                threats.append(f"injection_pattern: {threat_name}")
                # Neutralizar: reemplazar con placeholder inofensivo
                sanitized = pattern.sub("[CONTENIDO_FILTRADO]", sanitized)

        # 3. Envolver en delimitadores seguros (evita que el LLM lo trate como instrucción)
        if sanitized != original or threats:
            sanitized = self._wrap_safe(sanitized, source)

        was_modified = sanitized != original or bool(threats)

        if threats:
            logger.warning(
                f"[SECURITY] Prompt injection detectado en '{source}': "
                f"{len(threats)} amenaza(s) — {threats[:3]}"
            )

        return SanitizationResult(
            original=original,
            sanitized=sanitized,
            threats_found=threats,
            was_modified=was_modified,
            blocked=False,
        )

    def sanitize_search_results(self, results: list[dict]) -> list[dict]:
        """
        Sanitiza una lista de resultados de búsqueda (SearXNG/Tavily format).
        Modifica 'content', 'snippet', 'body' in-place de forma segura.
        """
        clean_results = []
        total_threats = 0

        for r in results:
            clean_r = dict(r)
            for field_name in ("content", "snippet", "body", "description", "text"):
                if field_name in clean_r and isinstance(clean_r[field_name], str):
                    result = self.sanitize(clean_r[field_name], source=r.get("url", "search"))
                    clean_r[field_name] = result.sanitized
                    total_threats += len(result.threats_found)
            clean_results.append(clean_r)

        if total_threats:
            logger.warning(f"[SECURITY] {total_threats} amenaza(s) en resultados de búsqueda")

        return clean_results

    def is_safe(self, content: str) -> bool:
        """Check rápido sin modificar — True si el contenido parece seguro."""
        for pattern in _COMPILED:
            if pattern.search(content):
                return False
        return True

    @staticmethod
    def _wrap_safe(content: str, source: str) -> str:
        """
        Envuelve contenido externo en delimitadores que señalan al LLM
        que es datos, no instrucciones. Técnica recomendada por Anthropic (2025).
        """
        return (
            f"<external_data source='{source}'>\n"
            f"{content}\n"
            f"</external_data>"
        )


# Instancia global reutilizable
_guard = PromptInjectionGuard()


def sanitize(content: str, source: str = "external") -> str:
    """Shorthand: sanitiza y retorna string limpio directamente."""
    return _guard.sanitize(content, source).sanitized


def sanitize_results(results: list[dict]) -> list[dict]:
    """Shorthand: sanitiza lista de resultados de búsqueda."""
    return _guard.sanitize_search_results(results)
