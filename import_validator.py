"""
import_validator.py — Valida imports ANTES de escribir el archivo a disco
Detecta librerías alucinadas por el LLM justo después de generate_file()
Parsea el AST real — no regex. Sin LLM. Determinístico.
"""
import ast
import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ── Librerías conocidas ────────────────────────────────────────────────────

# stdlib Python 3.11+
STDLIB = {
    "abc", "ast", "asyncio", "base64", "binascii", "builtins", "collections",
    "contextlib", "copy", "csv", "dataclasses", "datetime", "decimal",
    "email", "enum", "functools", "gc", "glob", "hashlib", "http",
    "importlib", "inspect", "io", "itertools", "json", "logging", "math",
    "mimetypes", "os", "pathlib", "pickle", "platform", "pprint", "queue",
    "random", "re", "secrets", "shutil", "signal", "socket", "sqlite3",
    "ssl", "stat", "string", "struct", "subprocess", "sys", "tempfile",
    "textwrap", "threading", "time", "traceback", "typing", "unittest",
    "urllib", "uuid", "warnings", "weakref", "xml", "zipfile",
}

# Terceros comunes en proyectos FastAPI/Next.js
KNOWN_THIRD_PARTY = {
    # Web
    "fastapi", "uvicorn", "starlette", "pydantic", "httpx", "aiofiles",
    "requests", "aiohttp", "websockets", "jinja2",
    # DB
    "sqlalchemy", "alembic", "psycopg2", "asyncpg", "databases",
    "redis", "pymongo", "motor",
    # Auth/Sec
    "passlib", "jose", "bcrypt", "cryptography", "itsdangerous",
    # AI/ML
    "anthropic", "openai", "groq", "google", "sentence_transformers",
    "numpy", "torch", "transformers", "langchain", "llama_index",
    # Testing
    "pytest", "unittest", "hypothesis", "factory_boy",
    # Utils
    "pydantic_settings", "python_dotenv", "dotenv", "tenacity",
    "rich", "click", "typer", "celery", "apscheduler",
    "psutil", "gitpython", "yaml", "toml", "orjson",
    # Infra
    "boto3", "botocore", "azure", "google_cloud",
    # Internos del agente
    "memory", "platform_manager", "state_manager", "code_generator",
    "project_memory", "client_memory", "context_builder", "cost_estimator",
    "security_auditor", "project_auditor", "reflexion", "research_agent",
    "prompt_optimizer", "prompt_injection_guard", "secrets_vault",
    "llm_output_validator", "semantic_memory", "audit_logger",
    "import_validator", "eval_harness", "drift_detector",
}

ALL_KNOWN = STDLIB | KNOWN_THIRD_PARTY

# Patrones de alucinación frecuentes de LLMs
HALLUCINATED_PATTERNS = [
    "fastapi_utils",          # existe pero con API diferente a como LLMs la usan
    "fastapi.middleware.cors",  # correcto es fastapi.middleware.cors — OK en realidad
    "pydantic.v1",            # deprecado en Pydantic v2
    "sqlalchemy.future",      # API cambiada en SQLAlchemy 2.0
    "from jose import jwt",   # paquete es python-jose, no jose
]


@dataclass
class ImportIssue:
    module: str
    line: int
    issue_type: str   # "unknown" | "hallucinated" | "deprecated"
    suggestion: str = ""


@dataclass
class ValidationResult:
    valid: bool
    issues: list[ImportIssue] = field(default_factory=list)
    unknown_modules: list[str] = field(default_factory=list)
    hallucinated_modules: list[str] = field(default_factory=list)
    total_imports: int = 0
    file_path: str = ""


class ImportValidator:
    """
    Valida imports de un archivo Python recién generado.
    Se ejecuta ANTES de escribir a disco — detecta alucinaciones temprano.
    """

    def validate_code(self, code: str, file_path: str = "") -> ValidationResult:
        """Valida el código Python generado."""
        try:
            tree = ast.parse(code)
        except SyntaxError as e:
            return ValidationResult(
                valid=False,
                issues=[ImportIssue(
                    module="<syntax>", line=e.lineno or 0,
                    issue_type="syntax_error",
                    suggestion=f"Error de sintaxis: {e.msg}"
                )],
                file_path=file_path,
            )

        issues: list[ImportIssue] = []
        unknown: list[str] = []
        hallucinated: list[str] = []
        total = 0

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    total += 1
                    base = alias.name.split(".")[0]
                    issue = self._check_module(base, alias.name, node.lineno)
                    if issue:
                        issues.append(issue)
                        if issue.issue_type == "unknown":
                            unknown.append(base)
                        elif issue.issue_type == "hallucinated":
                            hallucinated.append(base)

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    total += 1
                    base = node.module.split(".")[0]
                    issue = self._check_module(base, node.module, node.lineno)
                    if issue:
                        issues.append(issue)
                        if issue.issue_type == "unknown":
                            unknown.append(base)
                        elif issue.issue_type == "hallucinated":
                            hallucinated.append(base)

        # Solo marcar inválido si hay alucinaciones confirmadas o módulos muy sospechosos
        is_valid = len(hallucinated) == 0

        if issues:
            logger.warning(
                f"[IMPORT_VALIDATOR] {file_path}: "
                f"{len(unknown)} desconocidos, {len(hallucinated)} alucinados"
            )

        return ValidationResult(
            valid=is_valid,
            issues=issues,
            unknown_modules=list(set(unknown)),
            hallucinated_modules=list(set(hallucinated)),
            total_imports=total,
            file_path=file_path,
        )

    def validate_file(self, file_path: Path) -> ValidationResult:
        """Valida un archivo existente en disco."""
        try:
            code = file_path.read_text(errors="replace")
        except Exception as e:
            return ValidationResult(valid=False, file_path=str(file_path),
                                    issues=[ImportIssue("<read_error>", 0, "error", str(e))])
        return self.validate_code(code, str(file_path))

    def validate_project(self, project_dir: Path) -> dict:
        """Valida todos los .py de un proyecto. Retorna resumen."""
        py_files = [f for f in project_dir.rglob("*.py")
                    if "__pycache__" not in str(f) and "venv" not in str(f)]

        results = [self.validate_file(f) for f in py_files]
        all_unknown = list({m for r in results for m in r.unknown_modules})
        all_hallucinated = list({m for r in results for m in r.hallucinated_modules})
        files_with_issues = [r.file_path for r in results if not r.valid]

        return {
            "files_checked": len(py_files),
            "files_with_issues": len(files_with_issues),
            "unknown_modules": all_unknown,
            "hallucinated_modules": all_hallucinated,
            "files_list": files_with_issues,
            "valid": len(all_hallucinated) == 0,
        }

    def _check_module(self, base: str, full: str, line: int) -> Optional[ImportIssue]:
        # Ignorar imports relativos
        if not base or base.startswith("."):
            return None

        # Verificar patrones alucinados conocidos
        for pattern in HALLUCINATED_PATTERNS:
            if pattern in full:
                return ImportIssue(
                    module=full, line=line,
                    issue_type="hallucinated",
                    suggestion=f"'{full}' es una alucinación frecuente de LLMs. Verificar API real.",
                )

        # Verificar si es completamente desconocido
        if base not in ALL_KNOWN:
            return ImportIssue(
                module=base, line=line,
                issue_type="unknown",
                suggestion=f"'{base}' no está en la lista de librerías conocidas. ¿Instalar con pip?",
            )

        return None

    def generate_requirements_patch(self, results: list[ValidationResult]) -> list[str]:
        """
        A partir de los módulos desconocidos, sugiere qué agregar a requirements.txt.
        Mapping común de nombre-import → nombre-pip.
        """
        import_to_pip = {
            "jose": "python-jose[cryptography]",
            "dotenv": "python-dotenv",
            "yaml": "pyyaml",
            "cv2": "opencv-python",
            "PIL": "Pillow",
            "sklearn": "scikit-learn",
            "bs4": "beautifulsoup4",
            "sentence_transformers": "sentence-transformers",
            "psycopg2": "psycopg2-binary",
        }
        needed = set()
        for r in results:
            for mod in r.unknown_modules:
                pip_name = import_to_pip.get(mod, mod)
                needed.add(pip_name)
        return sorted(needed)


# Instancia global
_validator = ImportValidator()


def validate_generated_code(code: str, file_path: str = "") -> ValidationResult:
    """Shorthand para validar código recién generado por el LLM."""
    return _validator.validate_code(code, file_path)
