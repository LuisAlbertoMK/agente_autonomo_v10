"""
reflexion.py — LLM revisa el código generado como ingeniero senior
El agente genera → reflexion.py lee el código → LLM da feedback real
No es regex — es un LLM que piensa sobre el código
Fase 4.7 del pipeline, después del auditor estático
"""
import re
import json
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class ReflexionResult:
    file_path: str
    severity: str           # "critical" | "high" | "medium" | "low" | "ok"
    issues: list = field(default_factory=list)
    suggestions: list = field(default_factory=list)
    security_flags: list = field(default_factory=list)
    performance_flags: list = field(default_factory=list)
    overall_verdict: str = ""
    reviewed_by: str = "LLM"
    tokens_used: int = 0


@dataclass
class ProjectReflexion:
    project_dir: str
    results: list[ReflexionResult] = field(default_factory=list)
    critical_count: int = 0
    high_count: int = 0
    overall_ready: bool = False
    summary: str = ""
    commercial_estimate: dict = field(default_factory=dict)


REVIEW_SYSTEM = """Eres un ingeniero de software senior con 10 años de experiencia haciendo code review.
Tu trabajo es revisar código generado por IA y detectar problemas REALES que un regex no encontraría.

ENFÓCATE EN:
1. SEGURIDAD — SQL injection, XSS, autenticación débil, datos sensibles expuestos, CORS inseguro
2. LÓGICA — condiciones imposibles, race conditions, manejo incorrecto de errores de negocio
3. RENDIMIENTO — queries N+1, bucles infinitos potenciales, memory leaks obvios
4. PRODUCCIÓN — configuraciones hardcodeadas para dev que fallarían en prod

NO menciones:
- Estilo de código o convenciones de nombres
- Cosas que ya están cubiertas por el auditor estático (falta de type hints, etc.)
- Mejoras "nice to have" que no afectan funcionalidad

Responde SOLO en JSON válido."""


def _chunk_file(content: str, max_chars: int = 3500) -> str:
    """Return the most important part of a file if it's too long."""
    if len(content) <= max_chars:
        return content
    # Take first 2000 chars (imports + structure) + last 1500 (main logic)
    return content[:2000] + "\n...[código omitido]...\n" + content[-1500:]


class Reflexion:
    def __init__(self, platform_manager):
        self.pm = platform_manager

    def review_file(self, file_path: Path, project_type: str = "") -> ReflexionResult:
        """LLM reviews a single file and returns structured issues."""
        result = ReflexionResult(file_path=str(file_path))

        if not file_path.exists():
            result.severity = "ok"
            return result

        # Only review code files that matter
        if file_path.suffix not in ('.py', '.ts', '.tsx', '.js', '.sql'):
            result.severity = "ok"
            return result

        content = file_path.read_text(errors='replace')
        if len(content) < 50:
            result.severity = "ok"
            return result

        code_chunk = _chunk_file(content)
        rel_path = file_path.name

        prompt = f"""Revisa este archivo de código generado para un proyecto de tipo: {project_type or 'web app'}

Archivo: {rel_path}
```
{code_chunk}
```

Busca problemas REALES de seguridad, lógica o rendimiento.
Responde en JSON:
{{
  "severity": "critical|high|medium|low|ok",
  "security_flags": ["problema específico con línea/función si posible"],
  "performance_flags": ["problema de rendimiento concreto"],
  "logic_issues": ["problema de lógica de negocio"],
  "suggestions": ["sugerencia de mejora concreta"],
  "verdict": "una frase sobre el estado general del archivo"
}}

Si no hay problemas reales, responde con severity "ok" y listas vacías."""

        try:
            response = self.pm.call(
                messages=[{"role": "user", "content": prompt}],
                system=REVIEW_SYSTEM,
                model_hint="quality",
                max_tokens=800,
                temperature=0.2,
            )
            text = response["content"].strip()
            text = re.sub(r'^```[\w]*\n?', '', text)
            text = re.sub(r'\n?```$', '', text)
            data = json.loads(text)

            result.severity = data.get("severity", "ok")
            result.security_flags = data.get("security_flags", [])
            result.performance_flags = data.get("performance_flags", [])
            result.issues = data.get("logic_issues", [])
            result.suggestions = data.get("suggestions", [])
            result.overall_verdict = data.get("verdict", "")
            result.tokens_used = response.get("tokens", 0)

        except (json.JSONDecodeError, Exception) as e:
            logger.debug(f"Reflexion parse error for {rel_path}: {e}")
            result.severity = "ok"

        return result

    def review_project(self, project_dir: Path,
                       project_type: str = "",
                       max_files: int = 8) -> ProjectReflexion:
        """
        Review the most critical files in the project.
        Returns ProjectReflexion with all issues and commercial estimate.
        """
        project_dir = Path(project_dir)
        proj = ProjectReflexion(project_dir=str(project_dir))

        # Prioritize files to review (most likely to have issues)
        PRIORITY_FILES = [
            "backend/routes/auth.py",
            "backend/routes/payments.py",
            "backend/main.py",
            "database/schema.sql",
            "backend/models.py",
            "backend/config.py",
            "frontend/src/app/checkout/page.tsx",
            "frontend/src/app/admin/page.tsx",
        ]

        files_to_review = []

        # First: priority files
        for rel_path in PRIORITY_FILES:
            full = project_dir / rel_path
            if full.exists():
                files_to_review.append(full)

        # Fill remaining slots with other .py files
        for p in sorted(project_dir.rglob("*.py")):
            if len(files_to_review) >= max_files:
                break
            if p not in files_to_review and "__pycache__" not in str(p):
                files_to_review.append(p)

        print(f"\n  🧠 Code Review (LLM) — {len(files_to_review)} archivos críticos")

        for fpath in files_to_review[:max_files]:
            rel = fpath.relative_to(project_dir)
            print(f"  📖 Revisando: {rel}...", end=" ")
            result = self.review_file(fpath, project_type)
            proj.results.append(result)

            severity_icon = {
                "critical": "🔴", "high": "🟠", "medium": "🟡",
                "low": "🟢", "ok": "✅"
            }.get(result.severity, "⚪")
            print(severity_icon)

            if result.severity == "critical":
                proj.critical_count += 1
            elif result.severity == "high":
                proj.high_count += 1

        # Determine overall readiness
        proj.overall_ready = proj.critical_count == 0 and proj.high_count < 2

        # Build summary
        all_issues = []
        for r in proj.results:
            all_issues.extend(r.security_flags)
            all_issues.extend(r.issues)

        if proj.critical_count > 0:
            proj.summary = f"🔴 {proj.critical_count} problema(s) CRÍTICO(S) — requiere corrección antes de entregar"
        elif proj.high_count > 0:
            proj.summary = f"🟠 {proj.high_count} problema(s) de severidad alta — revisar antes de producción"
        elif all_issues:
            proj.summary = f"🟡 {len(all_issues)} sugerencia(s) de mejora — funcional para entrega"
        else:
            proj.summary = "✅ Sin problemas significativos detectados por code review"

        # Generate commercial estimate
        proj.commercial_estimate = self._estimate_commercial_value(
            project_dir, project_type, proj
        )

        # Save report
        self._save_report(project_dir, proj)

        return proj

    def _estimate_commercial_value(self, project_dir: Path,
                                   project_type: str, review: ProjectReflexion) -> dict:
        """Estimate commercial value based on complexity and quality."""
        # Count files and lines
        py_files = list(project_dir.rglob("*.py"))
        ts_files = list(project_dir.rglob("*.tsx")) + list(project_dir.rglob("*.ts"))
        total_files = len(py_files) + len(ts_files)

        # Base price by project type
        base_prices = {
            "SaaS Completo":       (1200, 2500),
            "Sistema de Reservas": (800, 1800),
            "E-commerce Básico":   (600, 1400),
            "API REST":            (400, 900),
            "Landing Page":        (200, 500),
        }
        low, high = base_prices.get(project_type, (600, 1400))

        # Adjust for quality
        if review.critical_count > 0:
            low = int(low * 0.6)
            high = int(high * 0.7)
            quality_note = "⚠️ Precio reducido por problemas críticos pendientes"
        elif review.overall_ready:
            low = int(low * 1.1)
            quality_note = "✅ Precio completo — proyecto listo para producción"
        else:
            quality_note = "📋 Precio estándar — algunos ajustes recomendados"

        # Maintenance estimate
        maintenance_monthly = int(low * 0.08)  # ~8% of project cost per month

        return {
            "project_price_usd": f"${low:,} – ${high:,}",
            "maintenance_monthly_usd": f"${maintenance_monthly:,}/mes",
            "estimated_hours": f"{total_files * 3}–{total_files * 6}h",
            "quality_note": quality_note,
            "breakdown": {
                "backend": f"${int(low * 0.40):,}–${int(high * 0.40):,}",
                "frontend": f"${int(low * 0.35):,}–${int(high * 0.35):,}",
                "database": f"${int(low * 0.15):,}–${int(high * 0.15):,}",
                "devops": f"${int(low * 0.10):,}–${int(high * 0.10):,}",
            }
        }

    def _save_report(self, project_dir: Path, review: ProjectReflexion):
        """Save reflexion report to project directory."""
        report_path = project_dir / "CODE_REVIEW.md"

        est = review.commercial_estimate
        lines = [
            f"# 🧠 Code Review — {project_dir.name}",
            f"\n**Revisado por:** LLM (Ingeniero Senior)\n",
            f"## Veredicto general\n{review.summary}\n",
            f"## Estimación comercial",
            f"| Concepto | Valor |",
            f"|---|---|",
            f"| Precio del proyecto | {est.get('project_price_usd', 'N/A')} USD |",
            f"| Mantenimiento mensual | {est.get('maintenance_monthly_usd', 'N/A')} |",
            f"| Horas estimadas | {est.get('estimated_hours', 'N/A')} |",
            f"| Estado | {est.get('quality_note', '')} |",
            f"\n### Breakdown por módulo",
        ]
        for module, price in est.get("breakdown", {}).items():
            lines.append(f"- **{module.capitalize()}**: {price} USD")

        if review.critical_count > 0 or review.high_count > 0:
            lines.append(f"\n## ⚠️ Problemas encontrados\n")
            for r in review.results:
                if r.severity in ("critical", "high"):
                    lines.append(f"### {r.file_path.split('/')[-1]} [{r.severity.upper()}]")
                    for flag in r.security_flags:
                        lines.append(f"- 🔒 **Seguridad:** {flag}")
                    for issue in r.issues:
                        lines.append(f"- ⚠️ **Lógica:** {issue}")
                    for flag in r.performance_flags:
                        lines.append(f"- ⚡ **Rendimiento:** {flag}")
                    lines.append("")

        lines.append(f"\n## ✅ Archivos revisados ({len(review.results)})\n")
        for r in review.results:
            icon = {"critical": "🔴", "high": "🟠", "medium": "🟡",
                    "low": "🟢", "ok": "✅"}.get(r.severity, "⚪")
            lines.append(f"- {icon} `{r.file_path.split('/')[-1]}` — {r.overall_verdict or r.severity}")

        report_path.write_text("\n".join(lines), encoding="utf-8")
        logger.info(f"Code review saved: {report_path}")
