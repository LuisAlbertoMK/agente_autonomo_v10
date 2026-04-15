"""
llm_output_validator.py — Validación Pydantic v2 de todos los outputs LLM
Si falla: retry automático con prompt corregido (máx 3 intentos)
Previene crashes por JSON malformado o campos alucinados
"""
import json
import re
import logging
from typing import Any, Optional, Type, TypeVar
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError, field_validator

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# ── Schemas de cada output LLM esperado ──────────────────────────────────────

class BriefSchema(BaseModel):
    project_name: str
    optimized_task: str
    explicit_features: list[str]
    implicit_features: list[str]
    complexity: str
    suggested_stack: str
    key_questions: list[str] = []
    business_description: str = ""
    estimated_screens: int = 5
    estimated_modules: int = 8

    @field_validator("complexity")
    @classmethod
    def validate_complexity(cls, v):
        allowed = {"simple", "medium", "complex"}
        return v if v in allowed else "medium"


class ArchitectureSchema(BaseModel):
    project_type: str
    stack: dict[str, str]
    components: list[dict]
    estimated_files: int
    rationale: str = ""

    @field_validator("estimated_files")
    @classmethod
    def clamp_files(cls, v):
        return max(3, min(v, 100))


class ReflexionItemSchema(BaseModel):
    severity: str
    issues: list[str] = []
    suggestions: list[str] = []
    security_flags: list[str] = []
    performance_flags: list[str] = []
    overall_verdict: str = ""

    @field_validator("severity")
    @classmethod
    def validate_severity(cls, v):
        allowed = {"critical", "high", "medium", "low", "ok"}
        return v if v in allowed else "medium"


class CommercialEstimateSchema(BaseModel):
    price_low: int
    price_high: int
    monthly_maintenance: int
    complexity_reason: str = ""

    @field_validator("price_low", "price_high", "monthly_maintenance")
    @classmethod
    def positive_values(cls, v):
        return max(0, v)


class DomainPatternSchema(BaseModel):
    domain: str
    patterns: list[str]
    tips: list[str] = []
    confidence: float = 0.5

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, v):
        return max(0.0, min(1.0, v))


# ── Validador principal ───────────────────────────────────────────────────────

@dataclass
class ValidationResult:
    success: bool
    data: Optional[Any]
    errors: list[str]
    attempts: int
    raw: str = ""


class LLMOutputValidator:
    """
    Valida y parsea outputs JSON del LLM contra schemas Pydantic.
    Retry automático con prompt de corrección si falla.
    """

    MAX_RETRIES = 3

    # Corrección de errores comunes de LLMs en JSON
    _CLEANERS = [
        (r"```json\s*", ""),
        (r"```\s*$", ""),
        (r"```", ""),
        (r",\s*}", "}"),       # trailing comma object
        (r",\s*]", "]"),       # trailing comma array
        (r"'([^']*)':", r'"\1":'),  # single quotes keys
        (r":\s*'([^']*)'", r': "\1"'),  # single quote values
        (r"True\b", "true"),
        (r"False\b", "false"),
        (r"None\b", "null"),
    ]

    def validate(
        self,
        raw: str,
        schema: Type[T],
        platform_manager=None,
        retry_prompt: str = "",
    ) -> ValidationResult:
        """
        Intenta parsear y validar `raw` contra `schema`.
        Si falla, reintenta hasta MAX_RETRIES veces con el LLM si está disponible.
        """
        for attempt in range(1, self.MAX_RETRIES + 1):
            cleaned = self._clean_json(raw)
            parsed, parse_error = self._try_parse(cleaned)

            if parsed is not None:
                validated, val_error = self._try_validate(parsed, schema)
                if validated is not None:
                    if attempt > 1:
                        logger.info(f"[VALIDATOR] {schema.__name__} validado en intento {attempt}")
                    return ValidationResult(
                        success=True, data=validated,
                        errors=[], attempts=attempt, raw=raw
                    )
                error_msg = str(val_error)
            else:
                error_msg = str(parse_error)

            logger.warning(f"[VALIDATOR] Intento {attempt}/{self.MAX_RETRIES} falló: {error_msg[:100]}")

            # Retry con LLM si disponible
            if attempt < self.MAX_RETRIES and platform_manager and retry_prompt:
                correction_prompt = self._build_correction_prompt(
                    raw, error_msg, schema, retry_prompt
                )
                try:
                    raw = platform_manager.complete(correction_prompt, max_tokens=1000)
                except Exception as e:
                    logger.warning(f"[VALIDATOR] Retry LLM falló: {e}")
                    break
            else:
                break

        # Último recurso: construir objeto con defaults
        fallback = self._build_fallback(raw, schema)
        return ValidationResult(
            success=False,
            data=fallback,
            errors=[f"Validación fallida tras {self.MAX_RETRIES} intentos"],
            attempts=self.MAX_RETRIES,
            raw=raw,
        )

    def _clean_json(self, raw: str) -> str:
        """Limpia formatos comunes de respuesta LLM antes de parsear."""
        cleaned = raw.strip()
        for pattern, replacement in self._CLEANERS:
            cleaned = re.sub(pattern, replacement, cleaned, flags=re.MULTILINE)
        # Extraer primer bloque JSON si hay texto adicional
        match = re.search(r'\{.*\}', cleaned, re.DOTALL)
        if match:
            cleaned = match.group(0)
        return cleaned.strip()

    def _try_parse(self, text: str) -> tuple[Optional[dict], Optional[Exception]]:
        try:
            return json.loads(text), None
        except json.JSONDecodeError as e:
            return None, e

    def _try_validate(self, data: dict, schema: Type[T]) -> tuple[Optional[T], Optional[Exception]]:
        try:
            return schema(**data), None
        except (ValidationError, TypeError) as e:
            return None, e

    def _build_correction_prompt(
        self, bad_output: str, error: str, schema: Type[T], original_prompt: str
    ) -> str:
        schema_fields = {
            name: str(field.annotation)
            for name, field in schema.model_fields.items()
        }
        return (
            f"Tu respuesta anterior tenía un error de formato:\n"
            f"ERROR: {error}\n\n"
            f"Respuesta anterior (incorrecta):\n{bad_output[:500]}\n\n"
            f"Schema requerido: {json.dumps(schema_fields, indent=2)}\n\n"
            f"Instrucción original: {original_prompt[:300]}\n\n"
            f"Responde SOLO con JSON válido que cumpla el schema."
        )

    def _build_fallback(self, raw: str, schema: Type[T]) -> Optional[T]:
        """Construye un objeto con defaults cuando todo falla."""
        try:
            defaults = {}
            for name, field in schema.model_fields.items():
                if field.default is not None:
                    defaults[name] = field.default
                elif field.annotation == str:
                    defaults[name] = ""
                elif field.annotation == int:
                    defaults[name] = 0
                elif field.annotation == float:
                    defaults[name] = 0.0
                elif field.annotation == bool:
                    defaults[name] = False
                elif hasattr(field.annotation, "__origin__"):  # list, dict
                    defaults[name] = []
            return schema(**defaults)
        except Exception:
            return None


# Instancia global
_validator = LLMOutputValidator()


def validate_llm_output(
    raw: str,
    schema: Type[T],
    platform_manager=None,
    retry_prompt: str = "",
) -> ValidationResult:
    """Shorthand global para validar output LLM."""
    return _validator.validate(raw, schema, platform_manager, retry_prompt)
