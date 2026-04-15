"""
feedback_loop.py — Valida código generado y aprende de fallos
Nivel 1 de automejora: cada generación → validación → memoria
"""
import re
import logging
from pathlib import Path
from memory import AgentMemory

logger = logging.getLogger(__name__)


class FeedbackLoop:
    def __init__(self):
        self.memory = AgentMemory()

    def validate_file(self, filepath: str, content: str) -> dict:
        """Validates generated file and records issues."""
        issues = []
        warnings = []

        # Security checks
        if re.search(r'sk-ant-[a-zA-Z0-9\-_]{20,}|sk-proj-[a-zA-Z0-9]{20,}|gsk_[a-zA-Z0-9]{20,}', content):
            issues.append("API key hardcodeada detectada")
            self.memory.remember("error", f"API key hardcodeada en {Path(filepath).name}",
                                 "El generador hardcodeó una API key. Reforzar instrucción en system prompt.",
                                 ["security", "api_key"])

        # Python specific
        if filepath.endswith('.py'):
            if 'import *' in content:
                warnings.append("Wildcard import detectado")
            if not re.search(r'try:|except ', content) and 'requests' in content:
                warnings.append("Llamada requests sin try/except")
            if 'print(' in content and 'import logging' not in content:
                warnings.append("Usando print() sin logging configurado")

        # Docker specific
        if 'dockerfile' in filepath.lower():
            if 'latest' in content.lower() and ':latest' in content.lower():
                warnings.append("Imagen Docker con tag :latest (no reproducible)")

        result = {
            "filepath": filepath,
            "valid": len(issues) == 0,
            "issues": issues,
            "warnings": warnings,
        }

        if issues:
            logger.warning(f"❌ Validación fallida {filepath}: {issues}")
        elif warnings:
            logger.info(f"⚠️  Advertencias en {filepath}: {warnings}")
        else:
            logger.info(f"✅ Validación OK: {filepath}")

        return result

    def validate_project(self, project_dir: Path) -> dict:
        """Validates all files in a project directory."""
        results = []
        for p in project_dir.rglob("*"):
            if p.is_file() and p.suffix in ('.py', '.ts', '.tsx', '.js', '.yml', 'Dockerfile'):
                try:
                    content = p.read_text(errors='replace')
                    result = self.validate_file(str(p.relative_to(project_dir)), content)
                    results.append(result)
                except Exception:
                    pass

        total = len(results)
        valid = sum(1 for r in results if r['valid'])
        all_issues = [issue for r in results for issue in r['issues']]

        return {
            "total_files": total,
            "valid_files": valid,
            "pass_rate": valid / total if total > 0 else 1.0,
            "issues": all_issues,
            "results": results,
        }
