"""
code_generator.py — Genera archivos via API + skills + memoria
Rutas únicas · Sin sobreescribir · Skills inyectados automáticamente
"""
import logging
import re
import unicodedata
from pathlib import Path
from typing import Optional

from memory import AgentMemory
from skill_loader import get_skills_for_file

logger = logging.getLogger(__name__)

OUTPUTS_DIR = Path(__file__).parent / "outputs"


def _safe_filename(name: str) -> str:
    """Convert filename to filesystem-safe path."""
    name = unicodedata.normalize('NFD', name)
    name = ''.join(c for c in name if unicodedata.category(c) != 'Mn')
    name = re.sub(r'[^\w\s/.\-]', '', name)
    name = re.sub(r'\s+', '_', name)
    return name


def _unique_path(base_dir: Path, filepath: str, counter_map: dict) -> Path:
    """Ensures unique path by appending counter if needed."""
    safe = _safe_filename(filepath)
    key = safe
    if key in counter_map:
        counter_map[key] += 1
        stem, _, ext = safe.rpartition(".")
        safe = f"{stem}_{counter_map[key]}.{ext}" if ext else f"{safe}_{counter_map[key]}"
    else:
        counter_map[key] = 0
    return base_dir / safe


class CodeGenerator:
    SYSTEM_BASE = """Eres un ingeniero de software senior experto en 2026.
Genera código de producción completo para el archivo solicitado.

REGLAS ABSOLUTAS:
1. Responde SOLO con el código del archivo. Sin explicaciones, sin bloques markdown.
2. El código debe ser completo y funcional, listo para ejecutar.
3. Siempre usar variables de entorno para configuraciones sensibles (nunca hardcodear).
4. Incluir manejo de errores con try/except y logging estructurado.
5. Añadir type hints en Python.
6. Código limpio, comentado donde sea necesario.
7. Si el archivo es SQL: incluir índices y constraints relevantes.
8. Si es Dockerfile: usar multi-stage build cuando aplique.
"""

    def __init__(self, platform_manager, project_dir: Path, project_type: str = "",
                 context_builder=None, domain_patterns: str = ""):
        self.pm = platform_manager
        self.project_dir = project_dir
        self.project_type = project_type
        self.memory = AgentMemory()
        self._counter_map: dict = {}
        self.generated_files: list = []
        self._failed_files: list = []
        self.context_builder = context_builder
        self.domain_patterns = domain_patterns
        self._all_components: list = []

    def generate_file(self, filepath: str, context: str,
                      questionnaire_summary: str = "") -> Optional[str]:
        """
        Generate a single file.
        Returns the actual path written, or None on failure.
        """
        # Build system prompt with skills + memory context
        skills = get_skills_for_file(filepath, self.project_type)
        memory_ctx = self.memory.get_context_for_file(filepath, self.project_type)

        system_parts = [self.SYSTEM_BASE]
        if skills:
            system_parts.append(f"\n# SKILLS RELEVANTES:\n{skills[:3000]}")
        if memory_ctx:
            system_parts.append(f"\n# ERRORES A EVITAR:\n{memory_ctx[:1500]}")

        # Cross-file coherence from context_builder
        if self.context_builder:
            coherence = self.context_builder.build_for_file(
                filepath, getattr(self, '_all_components', [])
            )
            if coherence:
                system_parts.append(f"\n{coherence}")
            specific = self.context_builder.get_coherence_instructions(filepath)
            if specific:
                system_parts.append(f"\n# INSTRUCCIONES DE COHERENCIA:\n{specific}")

        # Domain patterns from long-term memory
        if self.domain_patterns:
            system_parts.append(f"\n{self.domain_patterns[:1500]}")

        system = "\n".join(system_parts)

        user_msg = (
            f"Genera el archivo: {filepath}\n\n"
            f"CONTEXTO DEL PROYECTO:\n{context}\n\n"
        )
        if questionnaire_summary:
            user_msg += f"DETALLES DEL NEGOCIO:\n{questionnaire_summary}\n\n"

        user_msg += (
            f"Genera el contenido completo del archivo {filepath}. "
            f"Solo el código, sin bloques markdown ni explicaciones."
        )

        # Retry with backoff — LLM calls can fail due to rate limits or timeouts
        # Note: Ollama is exempt from cooldown/CB in call(), so it's always tried.
        # Cloud providers hit CB after 3 failures and get skipped automatically.
        result = None
        max_retries = 3
        for attempt in range(1, max_retries + 1):
            try:
                result = self.pm.call(
                    messages=[{"role": "user", "content": user_msg}],
                    system=system,
                    model_hint="default",
                    max_tokens=4096,
                    temperature=0.3,
                )
                break  # Success
            except Exception as e:
                logger.warning(f"[{attempt}/{max_retries}] Failed to generate {filepath}: {e}")
                if attempt < max_retries:
                    import time as _time
                    wait = 3 * attempt  # 3s, 6s
                    logger.info(f"  Retrying in {wait}s...")
                    _time.sleep(wait)
                else:
                    logger.error(f"❌ All {max_retries} attempts failed for {filepath}")
                    self._failed_files.append(filepath)
                    return None

        content = result["content"].strip()
        # Strip markdown code blocks if present
        content = re.sub(r'^```[\w]*\n', '', content)
        content = re.sub(r'\n```$', '', content)

        # M5: Validate imports BEFORE writing to disk
        if filepath.endswith(".py"):
            try:
                from import_validator import validate_generated_code
                val = validate_generated_code(content, filepath)
                if val.hallucinated_modules:
                    logger.warning(
                        f"[IMPORT_VALIDATOR] {filepath}: módulos alucinados detectados: "
                        f"{val.hallucinated_modules}"
                    )
                if val.unknown_modules:
                    logger.debug(f"[IMPORT_VALIDATOR] {filepath}: módulos desconocidos: {val.unknown_modules}")
            except Exception:
                pass

        # Write to disk
        out_path = _unique_path(self.project_dir, filepath, self._counter_map)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(content, encoding="utf-8")

        tokens = result.get("tokens", 0)
        provider = result.get("provider", "unknown")
        logger.info(f"✅ Generated: {out_path.relative_to(self.project_dir)} [{tokens} tokens, {provider}]")

        self.generated_files.append(str(out_path))
        return str(out_path)

    def generate_project(self, solution, questionnaire_answers: dict,
                         on_progress=None) -> list:
        """
        Generate all components of a project.
        Calls on_progress(component, i, total) if provided.
        Returns list of generated file paths.
        """
        components = solution.components
        self._all_components = components  # Store for cross-file coherence
        total = len(components)

        context = (
            f"Proyecto: {solution.project_type}\n"
            f"Stack: {solution.stack}\n"
            f"Descripción: {solution.description}\n"
            f"Stack detail: {solution.stack_detail}\n"
        )

        from questionnaire import Questionnaire
        q = Questionnaire("", questionnaire_answers)
        q_summary = q.summary()

        for i, component in enumerate(components):
            if on_progress:
                on_progress(component, i + 1, total)

            path = self.generate_file(component, context, q_summary)
            if path is None:
                logger.warning(f"⚠️  Skipped: {component}")

        return self.generated_files
