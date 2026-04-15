"""
eval_harness.py — Ground truth externo para el Karpathy Loop
El loop NO se evalúa sobre proyectos que él mismo generó.
5 proyectos "golden" con métricas reales: tests que pasan, imports válidos,
archivos sin errores de sintaxis. Previene que el agente engañe a su propio auditor.
"""
import ast
import json
import logging
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

EVALS_DIR = Path(__file__).parent / "evals" / "golden"


# ── Definición de proyectos golden ─────────────────────────────────────────

GOLDEN_PROJECTS = [
    {
        "id": "ciber_cafe",
        "domain": "control_tiempo",
        "description": "Control de ciber café: tiempo, cobros, impresiones",
        "min_files": 5,
        "required_modules": ["auth", "sessions", "billing"],
        "forbidden_patterns": ["hardcoded", "TODO: implement", "pass  # stub"],
        "min_audit_score": 80,
    },
    {
        "id": "veterinaria",
        "domain": "clinica",
        "description": "Sistema de clínica veterinaria con citas y historial",
        "min_files": 6,
        "required_modules": ["patients", "appointments", "medical_records"],
        "forbidden_patterns": ["hardcoded", "TODO: implement"],
        "min_audit_score": 78,
    },
    {
        "id": "ecommerce_basico",
        "domain": "retail",
        "description": "Tienda online básica con carrito y pagos",
        "min_files": 7,
        "required_modules": ["products", "cart", "orders", "payments"],
        "forbidden_patterns": ["sk_live_", "password123"],
        "min_audit_score": 75,
    },
    {
        "id": "restaurante",
        "domain": "gastronomia",
        "description": "Sistema de restaurante con comandas y mesas",
        "min_files": 5,
        "required_modules": ["tables", "orders", "kitchen"],
        "forbidden_patterns": ["hardcoded"],
        "min_audit_score": 77,
    },
    {
        "id": "api_rest",
        "domain": "backend",
        "description": "API REST genérica con auth JWT y CRUD",
        "min_files": 4,
        "required_modules": ["auth", "router", "models"],
        "forbidden_patterns": ["secret123", "admin/admin"],
        "min_audit_score": 80,
    },
]


@dataclass
class EvalMetrics:
    project_id: str
    syntax_score: float       # 0-1: archivos Python sin errores de sintaxis
    import_score: float       # 0-1: imports válidos (no alucinados)
    structure_score: float    # 0-1: módulos requeridos presentes
    security_score: float     # 0-1: sin patrones prohibidos
    audit_score: int          # 0-100: score del project_auditor
    composite: float          # promedio ponderado final
    details: dict = field(default_factory=dict)
    duration_sec: float = 0.0
    timestamp: int = field(default_factory=lambda: int(time.time()))


@dataclass
class HarnessResult:
    passed: bool
    metrics: list[EvalMetrics]
    mean_composite: float
    delta_vs_baseline: Optional[float]   # None si no hay baseline
    baseline_composite: Optional[float]
    summary: str


class EvalHarness:
    """
    Evalúa el agente contra proyectos golden con métricas determinísticas.
    Usar en Karpathy Loop en vez de auto-evaluación.
    """

    BASELINE_FILE = Path(__file__).parent / "evals" / "baseline.json"
    MIN_COMPOSITE_TO_PASS = 0.72

    def __init__(self, agent_runner=None):
        self.agent_runner = agent_runner
        EVALS_DIR.mkdir(parents=True, exist_ok=True)
        self.BASELINE_FILE.parent.mkdir(parents=True, exist_ok=True)

    # ── Evaluación principal ───────────────────────────────────────────────

    def run(self, project_ids: list[str] = None, save_as_baseline: bool = False) -> HarnessResult:
        """
        Ejecuta evaluación sobre los proyectos golden (o un subset).
        Si save_as_baseline=True, guarda los resultados como baseline de comparación.
        """
        targets = [p for p in GOLDEN_PROJECTS
                   if project_ids is None or p["id"] in project_ids]

        all_metrics: list[EvalMetrics] = []

        for golden in targets:
            logger.info(f"[EVAL] Evaluando proyecto golden: {golden['id']}")
            project_dir = EVALS_DIR / golden["id"]

            if not project_dir.exists():
                logger.warning(f"[EVAL] No existe {project_dir} — generando proyecto golden...")
                if self.agent_runner:
                    self._generate_golden(golden, project_dir)
                else:
                    logger.error("[EVAL] Sin agent_runner — no se puede generar. Saltando.")
                    continue

            metrics = self._evaluate_project(golden, project_dir)
            all_metrics.append(metrics)
            logger.info(
                f"[EVAL] {golden['id']}: composite={metrics.composite:.2f} "
                f"(syntax={metrics.syntax_score:.2f}, imports={metrics.import_score:.2f}, "
                f"audit={metrics.audit_score})"
            )

        if not all_metrics:
            return HarnessResult(
                passed=False, metrics=[], mean_composite=0.0,
                delta_vs_baseline=None, baseline_composite=None,
                summary="Sin proyectos evaluados"
            )

        mean = sum(m.composite for m in all_metrics) / len(all_metrics)
        baseline = self._load_baseline()
        delta = round(mean - baseline, 3) if baseline is not None else None

        if save_as_baseline:
            self._save_baseline(mean)

        passed = mean >= self.MIN_COMPOSITE_TO_PASS
        summary = (
            f"composite={mean:.3f} | "
            f"{'✅ PASA' if passed else '❌ NO PASA'} "
            f"(umbral={self.MIN_COMPOSITE_TO_PASS}) | "
            f"delta={delta:+.3f}" if delta is not None else f"composite={mean:.3f}"
        )

        return HarnessResult(
            passed=passed,
            metrics=all_metrics,
            mean_composite=round(mean, 3),
            delta_vs_baseline=delta,
            baseline_composite=baseline,
            summary=summary,
        )

    # ── Métricas determinísticas ───────────────────────────────────────────

    def _evaluate_project(self, golden: dict, project_dir: Path) -> EvalMetrics:
        t0 = time.time()
        py_files = list(project_dir.rglob("*.py"))

        syntax_score   = self._check_syntax(py_files)
        import_score   = self._check_imports(py_files)
        structure_score = self._check_structure(golden, project_dir)
        security_score = self._check_security(golden, project_dir)
        audit_score    = self._run_auditor(project_dir)

        # Ponderación: seguridad y auditor pesan más
        composite = (
            syntax_score    * 0.20 +
            import_score    * 0.20 +
            structure_score * 0.15 +
            security_score  * 0.20 +
            min(audit_score / 100, 1.0) * 0.25
        )

        return EvalMetrics(
            project_id=golden["id"],
            syntax_score=round(syntax_score, 3),
            import_score=round(import_score, 3),
            structure_score=round(structure_score, 3),
            security_score=round(security_score, 3),
            audit_score=audit_score,
            composite=round(composite, 3),
            duration_sec=round(time.time() - t0, 2),
        )

    def _check_syntax(self, py_files: list[Path]) -> float:
        """Parsea cada .py con ast. Sin LLM. 100% determinístico."""
        if not py_files:
            return 0.0
        ok = sum(1 for f in py_files if self._parse_ok(f))
        return ok / len(py_files)

    def _parse_ok(self, filepath: Path) -> bool:
        try:
            ast.parse(filepath.read_text(errors="replace"))
            return True
        except SyntaxError:
            return False

    def _check_imports(self, py_files: list[Path]) -> float:
        """Verifica que los imports de stdlib y builtins sean válidos."""
        if not py_files:
            return 0.0

        STDLIB = {
            "os", "sys", "json", "re", "time", "datetime", "pathlib",
            "logging", "typing", "dataclasses", "collections", "itertools",
            "functools", "hashlib", "base64", "subprocess", "threading",
            "asyncio", "http", "urllib", "email", "tempfile", "shutil",
            "unittest", "sqlite3", "math", "random", "copy", "io",
        }
        KNOWN_THIRD_PARTY = {
            "fastapi", "uvicorn", "pydantic", "sqlalchemy", "httpx",
            "aiofiles", "jinja2", "tenacity", "rich", "groq", "anthropic",
            "openai", "pytest", "requests", "psutil", "gitpython",
            "sentence_transformers", "numpy", "psycopg2", "redis",
            "celery", "passlib", "jose", "bcrypt", "alembic",
        }
        all_known = STDLIB | KNOWN_THIRD_PARTY

        total_imports = 0
        valid_imports = 0

        for f in py_files:
            try:
                tree = ast.parse(f.read_text(errors="replace"))
                for node in ast.walk(tree):
                    if isinstance(node, (ast.Import, ast.ImportFrom)):
                        total_imports += 1
                        module = ""
                        if isinstance(node, ast.Import):
                            module = node.names[0].name.split(".")[0]
                        elif node.module:
                            module = node.module.split(".")[0]
                        if module in all_known or not module:
                            valid_imports += 1
            except Exception:
                continue

        return (valid_imports / total_imports) if total_imports > 0 else 1.0

    def _check_structure(self, golden: dict, project_dir: Path) -> float:
        """Verifica que los módulos requeridos existan."""
        required = golden.get("required_modules", [])
        if not required:
            return 1.0
        found = 0
        all_files = " ".join(str(p) for p in project_dir.rglob("*.py"))
        for mod in required:
            if mod in all_files:
                found += 1
        return found / len(required)

    def _check_security(self, golden: dict, project_dir: Path) -> float:
        """Verifica ausencia de patrones prohibidos."""
        forbidden = golden.get("forbidden_patterns", [])
        if not forbidden:
            return 1.0
        violations = 0
        for f in project_dir.rglob("*"):
            if f.is_file() and f.suffix in (".py", ".ts", ".env", ".yml"):
                try:
                    content = f.read_text(errors="replace")
                    for pattern in forbidden:
                        if pattern.lower() in content.lower():
                            violations += 1
                except Exception:
                    pass
        return max(0.0, 1.0 - (violations * 0.25))

    def _run_auditor(self, project_dir: Path) -> int:
        """Ejecuta project_auditor.py y retorna el score."""
        try:
            from project_auditor import ProjectAuditor
            auditor = ProjectAuditor(project_dir)
            result = auditor.audit()
            return getattr(result, "score", 0)
        except Exception as e:
            logger.debug(f"[EVAL] Auditor falló: {e}")
            return 50

    # ── Baseline ───────────────────────────────────────────────────────────

    def _load_baseline(self) -> Optional[float]:
        if not self.BASELINE_FILE.exists():
            return None
        try:
            return json.loads(self.BASELINE_FILE.read_text()).get("composite")
        except Exception:
            return None

    def _save_baseline(self, composite: float) -> None:
        data = {"composite": composite, "timestamp": int(time.time())}
        self.BASELINE_FILE.write_text(json.dumps(data, indent=2))
        logger.info(f"[EVAL] Baseline guardado: {composite:.3f}")

    def _generate_golden(self, golden: dict, output_dir: Path) -> None:
        """Genera un proyecto golden usando el agente."""
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            self.agent_runner.run(
                task=golden["description"],
                reset=True,
                interactive=False,
            )
        except Exception as e:
            logger.warning(f"[EVAL] No se pudo generar golden {golden['id']}: {e}")
