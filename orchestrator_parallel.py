"""
orchestrator_parallel.py — Generación paralela de subagentes
Backend · Frontend · Database · DevOps — al mismo tiempo
3-5x más rápido que generación secuencial para proyectos grandes
"""
import json
import logging
import threading
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed, Future
from typing import Optional
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

OUTPUTS_DIR = Path(__file__).parent / "outputs"


@dataclass
class SubAgentTask:
    name: str                        # "backend", "frontend", "database", "devops"
    components: list                 # list of file paths to generate
    context: str = ""
    questionnaire_summary: str = ""
    priority: int = 1                # lower = higher priority


@dataclass
class SubAgentResult:
    task_name: str
    files_generated: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    tokens_used: int = 0
    duration_s: float = 0.0
    success: bool = False


class ParallelOrchestrator:
    # Component grouping by subagent
    COMPONENT_GROUPS = {
        "database": [
            "database/schema.sql",
        ],
        "backend": [
            "backend/main.py", "backend/models.py", "backend/config.py",
            "backend/routes/auth.py", "backend/routes/products.py",
            "backend/routes/orders.py", "backend/routes/payments.py",
            "backend/routes/admin.py", "backend/routes/appointments.py",
            "backend/routes/availability.py", "backend/routes/notifications.py",
            "backend/Dockerfile", "backend/requirements.txt",
        ],
        "frontend": [
            "frontend/package.json", "frontend/pnpm-lock.yaml",
            "frontend/src/app/page.tsx", "frontend/src/app/admin/page.tsx",
            "frontend/src/app/checkout/page.tsx", "frontend/src/app/book/page.tsx",
            "frontend/src/app/dashboard/page.tsx",
            "frontend/src/app/mobile/page.tsx",
            "frontend/Dockerfile",
        ],
        "devops": [
            "docker-compose.yml", ".env.example", ".gitignore",
            "README.md", "RESULTADO_FINAL.md",
        ],
        "mobile": [
            "frontend/public/manifest.json",
            "frontend/public/sw.js",
        ],
    }

    def __init__(self, platform_manager, project_dir: Path,
                 project_type: str = "", max_workers: int = 3):
        self.pm = platform_manager
        self.project_dir = Path(project_dir)
        self.project_type = project_type
        self.max_workers = max_workers
        self._results: list[SubAgentResult] = []
        self._lock = threading.Lock()

    def _assign_to_group(self, components: list) -> dict:
        """Assign components to subagent groups."""
        groups: dict = {k: [] for k in self.COMPONENT_GROUPS}
        groups["other"] = []

        for comp in components:
            assigned = False
            for group_name, patterns in self.COMPONENT_GROUPS.items():
                # Match by prefix or exact name
                for pattern in patterns:
                    if comp == pattern or comp.startswith(pattern.rstrip("*")):
                        groups[group_name].append(comp)
                        assigned = True
                        break
                if assigned:
                    break
            if not assigned:
                groups["other"].append(comp)

        return {k: v for k, v in groups.items() if v}  # Remove empty groups

    def _run_subagent(self, task: SubAgentTask) -> SubAgentResult:
        """Run a single subagent task (runs in thread)."""
        import time
        from code_generator import CodeGenerator
        from memory import AgentMemory

        result = SubAgentResult(task_name=task.name)
        t0 = time.monotonic()

        try:
            gen = CodeGenerator(self.pm, self.project_dir, self.project_type)
            logger.info(f"  [{task.name}] Starting: {len(task.components)} files")

            for component in task.components:
                path = gen.generate_file(component, task.context,
                                         task.questionnaire_summary)
                if path:
                    result.files_generated.append(path)
                    with self._lock:
                        print(f"  ✅ [{task.name}] {component}")
                else:
                    result.errors.append(f"Failed: {component}")
                    with self._lock:
                        print(f"  ⚠️  [{task.name}] Failed: {component}")

            result.success = len(result.errors) == 0
            result.tokens_used = sum(v.get("tokens_used", 0)
                                     for v in self.pm.status().values())
        except Exception as e:
            result.errors.append(str(e))
            logger.error(f"  [{task.name}] Error: {e}")

        result.duration_s = time.monotonic() - t0
        logger.info(f"  [{task.name}] Done: {len(result.files_generated)} files in {result.duration_s:.1f}s")
        return result

    def generate_parallel(self, components: list, context: str,
                          questionnaire_summary: str = "",
                          on_complete=None) -> list[SubAgentResult]:
        """
        Generate all components in parallel subagents.
        Returns list of SubAgentResult per group.
        """
        groups = self._assign_to_group(components)

        # Build tasks — database goes first (sequential since others depend on schema)
        db_task = None
        parallel_tasks = []

        for group_name, group_components in groups.items():
            task = SubAgentTask(
                name=group_name,
                components=group_components,
                context=context,
                questionnaire_summary=questionnaire_summary,
                priority=1 if group_name == "database" else 2
            )
            if group_name == "database":
                db_task = task
            else:
                parallel_tasks.append(task)

        print(f"\n  🚀 Generación paralela: {len(groups)} subagentes")
        print(f"  Grupos: {list(groups.keys())}\n")

        all_results = []

        # Step 1: Database first (schema needed by backend/frontend)
        if db_task:
            print(f"  [1/2] Base de datos (prerequisito)...")
            db_result = self._run_subagent(db_task)
            all_results.append(db_result)
            if not db_result.success:
                print(f"  ⚠️  Database generation had errors, continuing anyway")

        # Step 2: All other subagents in parallel
        if parallel_tasks:
            print(f"\n  [2/2] {len(parallel_tasks)} subagentes en paralelo...\n")
            with ThreadPoolExecutor(max_workers=min(self.max_workers,
                                                     len(parallel_tasks))) as executor:
                futures: dict[Future, SubAgentTask] = {
                    executor.submit(self._run_subagent, task): task
                    for task in parallel_tasks
                }
                for future in as_completed(futures):
                    result = future.result()
                    all_results.append(result)
                    if on_complete:
                        on_complete(result)

        # Summary
        total_files = sum(len(r.files_generated) for r in all_results)
        total_errors = sum(len(r.errors) for r in all_results)
        max_duration = max((r.duration_s for r in all_results), default=0)

        print(f"\n  📊 Generación paralela completa:")
        print(f"     Archivos: {total_files} | Errores: {total_errors} | Tiempo: {max_duration:.1f}s")

        if parallel_tasks:
            seq_estimate = sum(r.duration_s for r in all_results)
            speedup = seq_estimate / max(max_duration, 0.1)
            print(f"     Speedup vs. secuencial: ~{speedup:.1f}x más rápido")

        self._results = all_results
        return all_results

    def get_all_generated_files(self) -> list:
        return [f for r in self._results for f in r.files_generated]
