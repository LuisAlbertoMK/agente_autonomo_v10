"""
project_error_solver.py — Karpathy Loop sobre errores REALES del proyecto
100 intentos de solución basados en logs de ejecución reales
Diferente de karpathy_loop_real.py (ese mejora el AGENTE, este mejora el PROYECTO)
"""
import re
import json
import time
import logging
import subprocess
import sys
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class ErrorSolution:
    attempt: int
    error_category: str
    hypothesis: str
    files_changed: list
    test_passed: bool
    delta: float = 0.0
    note: str = ""


class ProjectErrorSolver:
    MAX_ATTEMPTS = 100
    MIN_IMPROVEMENT = 0.5  # Minimum score delta to commit

    def __init__(self, platform_manager, project_dir: Path):
        self.pm = platform_manager
        self.project_dir = Path(project_dir)
        self.attempts: list[ErrorSolution] = []
        self._history_file = project_dir / "error_solver_history.json"

    def _load_errors(self) -> list:
        """Load errors from test_report.json and test_logs.txt."""
        errors = []

        # From test runner report
        report_file = self.project_dir / "test_report.json"
        if report_file.exists():
            try:
                report = json.loads(report_file.read_text())
                errors.extend(report.get("errors_found", []))
                for r in report.get("pytest_results", []):
                    if not r.get("passed") and r.get("error"):
                        errors.append({
                            "category": "pytest_failure",
                            "message": r["error"][:300],
                            "source": "pytest"
                        })
            except Exception:
                pass

        # From raw logs
        log_file = self.project_dir / "test_logs.txt"
        if log_file.exists():
            logs = log_file.read_text()
            # Extract error lines
            for line in logs.splitlines():
                if any(kw in line for kw in ["ERROR", "Error:", "Exception", "Traceback"]):
                    errors.append({
                        "category": "log_error",
                        "message": line.strip()[:200],
                        "source": "docker_logs"
                    })

        return errors[:50]  # Max 50 errors to process

    def _measure_score(self) -> float:
        """Run tests and return a numeric score."""
        from test_runner import TestRunner
        runner = TestRunner(self.project_dir)
        report = runner.run(keep_running=False)

        # Score: percentage of tests passing + no errors
        base_score = (report.passed_tests / max(report.total_tests, 1)) * 70
        error_penalty = min(len(report.errors_found) * 5, 30)
        docker_bonus = 20 if report.docker_up else 0
        http_bonus = 10 if any(h.get("passed") for h in report.health_checks) else 0

        return base_score - error_penalty + docker_bonus + http_bonus

    def _propose_fix(self, errors: list, attempt_n: int) -> Optional[dict]:
        """Ask LLM to propose a fix for the current errors."""
        history_text = self._format_history()
        errors_text = "\n".join(
            f"- [{e['category']}] {e['message']}"
            for e in errors[:10]
        )

        # List relevant project files
        files_list = []
        for p in self.project_dir.rglob("*.py"):
            if "node_modules" not in str(p) and "__pycache__" not in str(p):
                files_list.append(str(p.relative_to(self.project_dir)))
        files_list = files_list[:20]

        system = """Eres un ingeniero de software senior debuggeando un proyecto.
Analiza los errores, propón UN fix específico, y provee el código corregido.
Responde SOLO en JSON válido."""

        prompt = f"""Intento #{attempt_n} de corrección de errores del proyecto.

ERRORES ACTUALES:
{errors_text}

ARCHIVOS DISPONIBLES:
{chr(10).join(files_list[:15])}

HISTORIAL DE INTENTOS PREVIOS:
{history_text}

Propón el siguiente fix. Responde SOLO en JSON:
{{
  "hypothesis": "el error X ocurre porque Y, lo voy a resolver con Z",
  "error_category": "categoria_del_error_principal",
  "target_file": "ruta/relativa/al/archivo.py",
  "change_description": "qué cambio específico haré",
  "new_content": "contenido COMPLETO del archivo corregido"
}}

REGLAS:
- Cambia UN solo archivo por intento
- Propón la solución más directa al error más crítico
- No repitas fixes que ya fallaron según el historial
- Si el error es de dependencias faltantes, modifica requirements.txt
- Si es un error de importación, corrige el import en el archivo fuente"""

        try:
            # Read the target file to give LLM context
            result = self.pm.call(
                messages=[{"role": "user", "content": prompt}],
                system=system,
                model_hint="free",
                max_tokens=4096,
                temperature=0.4,
            )
            text = result["content"].strip()
            text = re.sub(r'^```[\w]*\n?', '', text)
            text = re.sub(r'\n?```$', '', text)
            return json.loads(text)
        except Exception as e:
            logger.warning(f"Fix proposal failed: {e}")
            return None

    def _apply_fix(self, fix: dict) -> list:
        """Apply the proposed fix to the project files."""
        target = fix.get("target_file", "")
        new_content = fix.get("new_content", "")

        if not target or not new_content:
            return []

        full_path = self.project_dir / target
        full_path.parent.mkdir(parents=True, exist_ok=True)

        # Backup original
        original = full_path.read_text() if full_path.exists() else ""

        full_path.write_text(new_content)
        return [(target, original)]

    def _revert_fix(self, changes: list):
        """Revert file changes."""
        for filepath, original in changes:
            full_path = self.project_dir / filepath
            if original:
                full_path.write_text(original)
            elif full_path.exists():
                full_path.unlink()

    def _git_commit(self, message: str):
        try:
            subprocess.run(["git", "add", "."], cwd=str(self.project_dir),
                          capture_output=True)
            subprocess.run(["git", "commit", "-m", f"fix: {message[:80]}"],
                          cwd=str(self.project_dir), capture_output=True)
        except Exception:
            pass

    def _format_history(self) -> str:
        if not self.attempts:
            return "(sin intentos previos)"
        recent = self.attempts[-10:]
        lines = []
        for a in recent:
            icon = "✅" if a.test_passed else "❌"
            lines.append(
                f"{icon} #{a.attempt} [{a.error_category}]: "
                f"{a.hypothesis[:60]} → {a.note[:40]}"
            )
        return "\n".join(lines)

    def _save_history(self):
        data = [a.__dict__ for a in self.attempts]
        self._history_file.write_text(json.dumps(data, indent=2))

    def solve(self, max_attempts: int = None,
              on_progress=None) -> dict:
        """
        Run the error solving loop.
        Returns summary dict with results.
        """
        max_attempts = max_attempts or self.MAX_ATTEMPTS

        errors = self._load_errors()
        if not errors:
            return {"status": "no_errors", "message": "No errors found to solve"}

        print(f"\n  🔧 Error Solver — {len(errors)} errores detectados")
        print(f"  Máximo {max_attempts} intentos (Karpathy Loop sobre errores reales)")

        best_score = self._measure_score()
        print(f"  Score inicial: {best_score:.1f}")

        solved_categories = set()

        for attempt_n in range(1, max_attempts + 1):
            # Re-load errors (some may be fixed)
            errors = self._load_errors()
            remaining_errors = [e for e in errors
                               if e["category"] not in solved_categories]

            if not remaining_errors:
                print(f"\n  🎉 ¡Todos los errores resueltos en {attempt_n-1} intentos!")
                break

            print(f"\n  [{attempt_n}/{max_attempts}] Intentando fix...", end=" ")

            # Propose fix
            fix = self._propose_fix(remaining_errors, attempt_n)
            if not fix:
                print("❌ Sin propuesta")
                continue

            print(f"→ {fix.get('target_file', '?')}")

            # Apply fix
            changes = self._apply_fix(fix)
            if not changes:
                continue

            # Measure new score
            new_score = self._measure_score()
            delta = new_score - best_score
            improved = delta >= self.MIN_IMPROVEMENT

            solution = ErrorSolution(
                attempt=attempt_n,
                error_category=fix.get("error_category", "unknown"),
                hypothesis=fix.get("hypothesis", ""),
                files_changed=[c[0] for c in changes],
                test_passed=improved,
                delta=delta,
                note="committed" if improved else f"reverted (delta={delta:.1f})"
            )
            self.attempts.append(solution)
            self._save_history()

            if improved:
                best_score = new_score
                self._git_commit(
                    f"error-solver #{attempt_n}: {fix.get('change_description', '')}"
                )
                solved_categories.add(fix.get("error_category", ""))
                print(f"  ✅ MEJORA: {best_score:.1f} (+{delta:.1f})")
            else:
                self._revert_fix(changes)
                print(f"  ↩️  Revertido ({delta:+.1f})")

            if on_progress:
                on_progress(attempt_n, max_attempts, best_score)

        # Final summary
        successful = [a for a in self.attempts if a.test_passed]
        summary = {
            "total_attempts": len(self.attempts),
            "successful_fixes": len(successful),
            "final_score": best_score,
            "categories_fixed": list(solved_categories),
            "remaining_errors": len(self._load_errors()),
        }

        print(f"\n  📊 Error Solver completado:")
        print(f"     Intentos: {summary['total_attempts']}")
        print(f"     Fixes aplicados: {summary['successful_fixes']}")
        print(f"     Score final: {summary['final_score']:.1f}")

        return summary
