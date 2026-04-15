"""
skill_loader.py — Detecta y carga skills relevantes según el archivo a generar
Skills en skills/**/*.md — leídos antes de cada llamada API
"""
import logging
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

SKILLS_DIR = Path(__file__).parent / "skills"

# Map keywords → skill files to load
SKILL_MAP = {
    "fastapi": ["backend/fastapi.md", "backend/python.md"],
    "main.py": ["backend/fastapi.md", "backend/python.md"],
    "routes": ["backend/fastapi.md", "backend/auth.md"],
    "auth": ["backend/auth.md"],
    "models.py": ["backend/python.md"],
    "requirements": ["backend/python.md"],
    "schema.sql": ["database/postgres.md"],
    "database": ["database/postgres.md"],
    "supabase": ["database/supabase.md"],
    "nextjs": ["frontend/nextjs.md", "frontend/typescript.md", "frontend/tailwind.md"],
    "tsx": ["frontend/nextjs.md", "frontend/typescript.md"],
    "frontend": ["frontend/nextjs.md", "frontend/tailwind.md", "frontend/frontend-professional.md"],
    "page.tsx": ["frontend/nextjs.md", "frontend/typescript.md"],
    "docker": ["devops/docker.md"],
    "dockerfile": ["devops/docker.md"],
    "docker-compose": ["devops/docker.md", "devops/deploy.md"],
    "deploy": ["devops/deploy.md"],
    "pwa": ["mobile/pwa.md"],
    "test": ["testing/pytest.md"],
    "pytest": ["testing/pytest.md"],
    "orchestrator": ["architecture/orchestrator.md"],
    "architect": ["architecture/software-architect.md"],
    "karpathy": ["improvement/karpathy-loop.md"],
    "agent": ["agentic/SKILL.md"],
    "prompt": ["prompting/prompt-optimizer.md"],
    "github": ["github/collaborator.md"],
    "readme": ["github/collaborator.md"],
    "srs": ["srs/generator.md"],
    "requirements_doc": ["requirements/analyst.md"],
    "audit": ["auditor/auditor.md", "auditor/criteria.md"],
    "seed": ["seeds/project-seeds.md"],
}

# Loaded skills cache
_cache: dict = {}


def _load_skill(skill_path: str) -> str:
    if skill_path in _cache:
        return _cache[skill_path]

    full_path = SKILLS_DIR / skill_path
    if full_path.exists():
        content = full_path.read_text(encoding="utf-8")
        _cache[skill_path] = content
        return content
    else:
        logger.debug(f"Skill not found: {skill_path}")
        return ""


def get_skills_for_file(filename: str, project_type: str = "") -> str:
    """Returns concatenated skill content for a given filename."""
    skills_to_load = set()

    name_lower = filename.lower()

    for keyword, skill_files in SKILL_MAP.items():
        if keyword in name_lower:
            skills_to_load.update(skill_files)

    # Project type hints
    project_lower = project_type.lower()
    if "saas" in project_lower or "ecommerce" in project_lower:
        skills_to_load.update(["backend/fastapi.md", "database/postgres.md"])
    if "frontend" in project_lower or "next" in project_lower:
        skills_to_load.update(["frontend/nextjs.md", "frontend/tailwind.md"])

    # Auto-inject seeds for all recognized project types
    seed_triggers = ["saas", "ecommerce", "tienda", "landing", "booking",
                     "reserva", "api", "microservicio", "plataforma"]
    if any(t in project_lower for t in seed_triggers):
        skills_to_load.add("seeds/project-seeds.md")

    if not skills_to_load:
        return ""

    parts = []
    for skill_path in sorted(skills_to_load):
        content = _load_skill(skill_path)
        if content:
            parts.append(f"# Skill: {skill_path}\n{content}\n---\n")

    return "\n".join(parts)


def list_available_skills() -> list:
    """Returns list of all available skill paths."""
    if not SKILLS_DIR.exists():
        return []
    return [
        str(p.relative_to(SKILLS_DIR))
        for p in SKILLS_DIR.rglob("*.md")
    ]
