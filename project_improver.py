"""
project_improver.py — Mejora proyectos existentes basado en encuesta del cliente
Flujo: proyecto existente + survey.md → analizar gaps → generar mejoras → re-auditar
SEPARADO del sistema de automejora del agente (que está en karpathy_loop_real.py)
"""
import re
import json
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

OUTPUTS_DIR = Path(__file__).parent / "outputs"


@dataclass
class ImprovementPlan:
    project_name: str
    survey_insights: dict = field(default_factory=dict)
    gaps_detected: list = field(default_factory=list)
    new_features_needed: list = field(default_factory=list)
    files_to_modify: list = field(default_factory=list)
    files_to_create: list = field(default_factory=list)
    priority: str = "medium"   # low/medium/high


class ProjectImprover:
    def __init__(self, platform_manager):
        self.pm = platform_manager

    def load_project(self, project_name: str) -> Optional[Path]:
        """Find project directory by name."""
        from state_manager import _slugify
        slug = _slugify(project_name)

        # Try exact match first
        candidates = [
            OUTPUTS_DIR / project_name,
            OUTPUTS_DIR / slug,
        ]
        # Fuzzy search
        if OUTPUTS_DIR.exists():
            for d in OUTPUTS_DIR.iterdir():
                if d.is_dir() and (slug in d.name or d.name in slug):
                    candidates.append(d)

        for path in candidates:
            if path.exists() and path.is_dir():
                return path
        return None

    def parse_survey(self, survey_path: str) -> dict:
        """Parse a completed client survey MD file."""
        path = Path(survey_path)
        if not path.exists():
            raise FileNotFoundError(f"Survey not found: {survey_path}")

        content = path.read_text()

        # Extract checked items [x] and text answers
        checked = re.findall(r'\[x\]\s+(.+)', content, re.IGNORECASE)
        answers = re.findall(r'_\(escribe(?:\s+tu\s+respuesta)?\s+aquí\)_\s*\n([^\n_]+)', content)

        # Extract specific sections
        new_features = []
        if "función" in content.lower() or "funcionalidad" in content.lower():
            feature_block = re.findall(r'\d\.\s+([^\n_]+)', content)
            new_features = [f.strip() for f in feature_block if len(f.strip()) > 5]

        return {
            "checked_items": [c.strip() for c in checked],
            "text_answers": [a.strip() for a in answers if len(a.strip()) > 3],
            "new_features": new_features[:10],
            "raw_content": content,
            "survey_path": str(path),
        }

    def analyze_gaps(self, project_dir: Path, survey_data: dict) -> ImprovementPlan:
        """Compare existing project with survey requirements to find gaps."""
        # Read existing code structure
        existing_files = []
        existing_routes = []
        for p in project_dir.rglob("*.py"):
            if "__pycache__" not in str(p):
                existing_files.append(str(p.relative_to(project_dir)))
                content = p.read_text(errors='replace')
                routes = re.findall(r'@app\.\w+\(["\']([^"\']+)["\']', content)
                routes += re.findall(r'@router\.\w+\(["\']([^"\']+)["\']', content)
                existing_routes.extend(routes)

        for p in project_dir.rglob("*.tsx"):
            if "node_modules" not in str(p):
                existing_files.append(str(p.relative_to(project_dir)))

        # Ask LLM to identify gaps
        prompt = f"""Proyecto existente tiene estos archivos:
{chr(10).join(existing_files[:20])}

Rutas/endpoints existentes: {existing_routes[:15]}

El cliente pidió estas mejoras en la encuesta:
Ítems marcados: {survey_data.get('checked_items', [])}
Nuevas funcionalidades: {survey_data.get('new_features', [])}
Respuestas de texto: {survey_data.get('text_answers', [])[:5]}

Identifica los gaps y qué modificar. Responde SOLO en JSON:
{{
  "gaps_detected": ["gap1: falta endpoint X", "gap2: UI no tiene pantalla Y"],
  "new_features_needed": ["feature1", "feature2"],
  "files_to_modify": ["backend/routes/auth.py"],
  "files_to_create": ["backend/routes/notifications.py", "frontend/src/app/profile/page.tsx"],
  "priority": "high|medium|low",
  "summary": "resumen en 2 líneas de lo que se necesita"
}}"""

        try:
            result = self.pm.call(
                messages=[{"role": "user", "content": prompt}],
                system="Eres un analista de requerimientos senior. Responde SOLO JSON válido.",
                model_hint="free",
                max_tokens=1000,
                temperature=0.3,
            )
            text = result["content"].strip()
            text = re.sub(r'^```[\w]*\n?', '', text)
            text = re.sub(r'\n?```$', '', text)
            data = json.loads(text)

            return ImprovementPlan(
                project_name=project_dir.name,
                survey_insights=survey_data,
                gaps_detected=data.get("gaps_detected", []),
                new_features_needed=data.get("new_features_needed", []),
                files_to_modify=data.get("files_to_modify", []),
                files_to_create=data.get("files_to_create", []),
                priority=data.get("priority", "medium"),
            )
        except Exception as e:
            logger.warning(f"Gap analysis failed: {e}")
            return ImprovementPlan(
                project_name=project_dir.name,
                survey_insights=survey_data,
                gaps_detected=["Could not auto-analyze — review manually"],
                new_features_needed=survey_data.get("new_features", []),
                files_to_create=[],
                files_to_modify=[],
            )

    def apply_improvements(self, project_dir: Path,
                           plan: ImprovementPlan) -> list:
        """Generate and apply improvements based on the plan."""
        from code_generator import CodeGenerator
        from state_manager import _slugify

        print(f"\n  🔄 Aplicando mejoras al proyecto: {project_dir.name}")
        print(f"  Gaps detectados: {len(plan.gaps_detected)}")
        print(f"  Archivos a crear: {len(plan.files_to_create)}")
        print(f"  Archivos a modificar: {len(plan.files_to_modify)}")

        gen = CodeGenerator(self.pm, project_dir)
        generated = []

        context = (
            f"PROYECTO EXISTENTE: {project_dir.name}\n"
            f"MEJORAS REQUERIDAS POR EL CLIENTE:\n"
            + "\n".join(f"- {g}" for g in plan.gaps_detected)
            + "\n\nNUEVAS FUNCIONALIDADES:\n"
            + "\n".join(f"- {f}" for f in plan.new_features_needed)
        )

        # Generate new files
        for filepath in plan.files_to_create:
            print(f"  ➕ Creando: {filepath}")
            path = gen.generate_file(filepath, context,
                                     questionnaire_summary=f"Mejora basada en encuesta: {plan.survey_insights.get('checked_items', [])[:3]}")
            if path:
                generated.append(path)

        # Re-generate modified files with new requirements
        for filepath in plan.files_to_modify:
            full_path = project_dir / filepath
            if full_path.exists():
                existing_code = full_path.read_text(errors='replace')
                enhanced_context = context + f"\n\nCÓDIGO ACTUAL A MEJORAR:\n{existing_code[:2000]}"
                print(f"  🔧 Mejorando: {filepath}")
                path = gen.generate_file(filepath, enhanced_context)
                if path:
                    generated.append(path)

        return generated

    def run(self, project_name: str, survey_path: str) -> dict:
        """
        Full improvement pipeline.
        1. Load project
        2. Parse survey
        3. Analyze gaps
        4. Apply improvements
        5. Re-audit
        """
        print(f"\n  📈 Project Improver: {project_name}")

        # 1. Find project
        project_dir = self.load_project(project_name)
        if not project_dir:
            return {"error": f"Proyecto '{project_name}' no encontrado en outputs/"}

        # 2. Parse survey
        try:
            survey_data = self.parse_survey(survey_path)
            print(f"  ✅ Encuesta cargada: {len(survey_data['checked_items'])} ítems")
        except Exception as e:
            return {"error": f"Error leyendo encuesta: {e}"}

        # 3. Analyze gaps
        plan = self.analyze_gaps(project_dir, survey_data)
        print(f"  ✅ Gaps: {len(plan.gaps_detected)}")

        # 4. Apply improvements
        generated = self.apply_improvements(project_dir, plan)

        # 5. Re-audit
        from project_auditor import ProjectAuditor
        auditor = ProjectAuditor(project_dir)
        audit = auditor.audit()
        new_score = audit["total_score"]

        # 6. Save improvement report
        report = {
            "project": project_name,
            "survey": survey_path,
            "plan": plan.__dict__,
            "files_generated": generated,
            "new_audit_score": new_score,
            "audit_status": audit["status"],
        }
        report_path = project_dir / "IMPROVEMENT_REPORT.md"
        report_path.write_text(
            f"# Reporte de Mejoras — {project_name}\n\n"
            f"**Basado en encuesta:** {survey_path}\n"
            f"**Nuevo score:** {new_score}/100\n\n"
            "## Gaps detectados\n"
            + "\n".join(f"- {g}" for g in plan.gaps_detected)
            + "\n\n## Archivos generados\n"
            + "\n".join(f"- `{f}`" for f in generated)
        )

        print(f"\n  ✅ Mejoras aplicadas. Nuevo score: {new_score}/100")
        return report
