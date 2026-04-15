"""
agent_feedback_logger.py — Registra sugerencias de mejora PARA EL AGENTE
NO para el proyecto — eso es project_improver.py
Ejemplo: "el agente generó un archivo sin .gitignore, reforzar C3"
"""
import json
import time
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

FEEDBACK_FILE = Path(__file__).parent / "states" / "agent_feedback.json"


@dataclass
class AgentFeedback:
    source: str           # "test_runner", "user", "auditor", "error_solver"
    category: str         # "prompt_quality", "code_quality", "security", "missing_feature"
    message: str
    suggestion: str
    severity: str = "medium"  # low/medium/high/critical
    project_context: str = ""
    timestamp: int = field(default_factory=lambda: int(time.time()))
    applied: bool = False


class AgentFeedbackLogger:
    def __init__(self):
        self.feedbacks = self._load()

    def _load(self) -> list:
        FEEDBACK_FILE.parent.mkdir(exist_ok=True)
        if FEEDBACK_FILE.exists():
            try:
                return json.loads(FEEDBACK_FILE.read_text())
            except Exception:
                pass
        return []

    def _save(self):
        FEEDBACK_FILE.write_text(json.dumps(self.feedbacks, indent=2))

    def log(self, source: str, category: str, message: str,
            suggestion: str, severity: str = "medium",
            project_context: str = "") -> int:
        """Log a feedback item. Returns ID."""
        fb = AgentFeedback(
            source=source, category=category, message=message,
            suggestion=suggestion, severity=severity,
            project_context=project_context,
        )
        self.feedbacks.append(fb.__dict__)
        self._save()
        logger.info(f"[AgentFeedback] [{severity}] {category}: {message[:80]}")
        return len(self.feedbacks) - 1

    def from_test_report(self, test_report: dict, project_name: str):
        """Auto-generate feedback from a test runner report."""
        errors = test_report.get("errors_found", [])
        for error in errors:
            category = self._error_to_category(error.get("category", ""))
            self.log(
                source="test_runner",
                category=category,
                message=f"[{project_name}] {error.get('message', '')[:150]}",
                suggestion=self._suggest_fix(error),
                severity="high" if "security" in category else "medium",
                project_context=project_name,
            )

    def from_audit_result(self, audit: dict, project_name: str):
        """Auto-generate feedback from audit results."""
        for criterion in audit.get("criteria", []):
            if criterion["score"] < 50:
                for gap in criterion.get("gaps", []):
                    self.log(
                        source="auditor",
                        category=f"criteria_{criterion['id'].lower()}",
                        message=f"[{project_name}] {criterion['name']}: {gap}",
                        suggestion=f"Reforzar instrucción para {criterion['name']} en system prompt del generador",
                        severity="high" if criterion["weight"] >= 12 else "medium",
                        project_context=project_name,
                    )

    def _error_to_category(self, error_cat: str) -> str:
        mapping = {
            "python_exception": "code_quality",
            "import_error": "dependency_management",
            "module_missing": "dependency_management",
            "db_error": "database_setup",
            "connection_refused": "docker_config",
            "syntax_error": "code_quality",
            "pytest_failure": "test_quality",
        }
        return mapping.get(error_cat, "general_quality")

    def _suggest_fix(self, error: dict) -> str:
        cat = error.get("category", "")
        suggestions = {
            "import_error": "Agregar verificación de importaciones al skill de backend. Asegurar que requirements.txt está completo.",
            "module_missing": "Actualizar dependency_installer.py para detectar módulos faltantes antes de ejecutar.",
            "db_connection": "Reforzar instrucciones de configuración de DATABASE_URL en .env.example generado.",
            "docker_up_failed": "Mejorar el template de docker-compose.yml en skills/devops/docker.md",
            "syntax_error": "El generador produjo código con errores de sintaxis. Agregar validación post-generación.",
            "pytest_failure": "Los tests generados fallan. Revisar skill de testing para generar tests más robustos.",
        }
        return suggestions.get(cat, "Revisar logs y reforzar instrucciones en el system prompt del generador")

    def get_pending(self, severity_min: str = "medium") -> list:
        """Get unapplied feedback items."""
        severity_order = ["low", "medium", "high", "critical"]
        min_idx = severity_order.index(severity_min)
        return [
            fb for fb in self.feedbacks
            if not fb.get("applied") and
            severity_order.index(fb.get("severity", "medium")) >= min_idx
        ]

    def mark_applied(self, feedback_id: int):
        if 0 <= feedback_id < len(self.feedbacks):
            self.feedbacks[feedback_id]["applied"] = True
            self._save()

    def summary(self) -> str:
        total = len(self.feedbacks)
        pending = len(self.get_pending())
        critical = len([f for f in self.feedbacks if f.get("severity") == "critical"])
        by_cat = {}
        for fb in self.feedbacks:
            cat = fb.get("category", "unknown")
            by_cat[cat] = by_cat.get(cat, 0) + 1

        lines = [
            f"\n📋 Agent Feedback Logger",
            f"  Total: {total} | Pendientes: {pending} | Críticos: {critical}",
            "\n  Por categoría:",
        ]
        for cat, count in sorted(by_cat.items(), key=lambda x: -x[1])[:5]:
            lines.append(f"    {cat}: {count}")

        return "\n".join(lines)

    def export_for_karpathy(self) -> str:
        """Export pending feedback as context for Karpathy Loop."""
        pending = self.get_pending(severity_min="medium")[:20]
        if not pending:
            return "No pending agent feedback."
        lines = ["# Feedback del agente (sugerencias de mejora):\n"]
        for fb in pending:
            lines.append(f"## {fb['category']} [{fb['severity']}]")
            lines.append(f"**Problema:** {fb['message']}")
            lines.append(f"**Sugerencia:** {fb['suggestion']}\n")
        return "\n".join(lines)
