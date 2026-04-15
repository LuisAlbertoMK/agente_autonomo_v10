"""
architecture_agent.py — Decide stack tecnológico + necesidad de app móvil
Basado en domain_context de research_agent + questionnaire answers
Produce architecture_decision.json
"""
import json
from typing import Optional
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class ArchitectureDecision:
    project_type: str
    stack: dict = field(default_factory=dict)
    components: list = field(default_factory=list)
    needs_mobile: bool = False
    mobile_type: str = ""          # "pwa", "react_native", "none"
    mobile_components: list = field(default_factory=list)
    database_schema_notes: str = ""
    security_plan: list = field(default_factory=list)
    estimated_complexity: str = "medium"  # low/medium/high
    estimated_hours: str = "40-80h"
    rationale: str = ""

    def to_dict(self) -> dict:
        return self.__dict__.copy()

    def total_components(self) -> list:
        return self.components + self.mobile_components


class ArchitectureAgent:

    # Component templates per project type
    COMPONENT_MAP = {
        "saas_completo": [
            "database/schema.sql",
            "backend/main.py", "backend/models.py", "backend/config.py",
            "backend/routes/auth.py", "backend/routes/products.py",
            "backend/routes/orders.py", "backend/routes/payments.py",
            "backend/routes/admin.py",
            "backend/Dockerfile", "backend/requirements.txt",
            "frontend/package.json", "frontend/pnpm-lock.yaml",
            "frontend/src/app/page.tsx", "frontend/src/app/admin/page.tsx",
            "frontend/src/app/checkout/page.tsx", "frontend/Dockerfile",
            "docker-compose.yml", ".env.example", ".gitignore", "README.md",
        ],
        "sistema_reservas": [
            "database/schema.sql",
            "backend/main.py", "backend/models.py", "backend/config.py",
            "backend/routes/auth.py", "backend/routes/appointments.py",
            "backend/routes/availability.py", "backend/routes/notifications.py",
            "backend/Dockerfile", "backend/requirements.txt",
            "frontend/package.json", "frontend/pnpm-lock.yaml",
            "frontend/src/app/page.tsx", "frontend/src/app/book/page.tsx",
            "frontend/src/app/dashboard/page.tsx", "frontend/Dockerfile",
            "docker-compose.yml", ".env.example", ".gitignore", "README.md",
        ],
        "ecommerce_basico": [
            "database/schema.sql",
            "backend/main.py", "backend/models.py",
            "backend/routes/products.py", "backend/routes/cart.py",
            "backend/Dockerfile", "backend/requirements.txt",
            "frontend/package.json", "frontend/pnpm-lock.yaml",
            "frontend/src/app/page.tsx", "frontend/src/app/cart/page.tsx",
            "frontend/Dockerfile",
            "docker-compose.yml", ".env.example", ".gitignore", "README.md",
        ],
        "landing": [
            "package.json", "pnpm-lock.yaml", "astro.config.mjs",
            "src/pages/index.astro", "src/components/Hero.astro",
            "src/components/Features.astro", "src/components/Contact.astro",
            "src/styles/global.css", "README.md",
        ],
        "api_rest": [
            "database/schema.sql",
            "main.py", "models.py", "config.py", "routes/api.py",
            "Dockerfile", "requirements.txt",
            ".env.example", ".gitignore", "README.md",
        ],
    }

    PWA_COMPONENTS = [
        "frontend/public/manifest.json",
        "frontend/public/sw.js",
        "frontend/src/app/mobile/page.tsx",
    ]

    def __init__(self, platform_manager):
        self.pm = platform_manager

    def decide(self, task: str, domain_context, answers: dict) -> ArchitectureDecision:
        """
        Make architecture decision combining research + questionnaire.
        domain_context: DomainContext from research_agent
        answers: dict from questionnaire
        """
        logger.info(f"🏗️  Decidiendo arquitectura para: {task}")
        print(f"\n  🏗️  Analizando arquitectura...")

        # Step 1: Determine project type from combined signals
        project_type = self._determine_project_type(task, domain_context, answers)

        # Step 2: Decide mobile
        needs_mobile, mobile_type = self._decide_mobile(domain_context, answers)

        # Step 3: Ask LLM for refinements
        decision = self._refine_with_llm(task, domain_context, answers,
                                          project_type, needs_mobile, mobile_type)

        # Step 4: Save
        self._save(task, decision)

        return decision

    def _determine_project_type(self, task: str, ctx, answers: dict) -> str:
        text = " ".join([task, str(answers)]).lower()
        if ctx:
            text += " " + " ".join(ctx.typical_services + ctx.key_features).lower()

        has_payments = any(w in text for w in
                          ["pago", "payment", "cobro", "mercadopago", "stripe"])
        has_inventory = any(w in text for w in ["inventario", "stock", "producto"])
        has_admin = any(w in text for w in ["admin", "panel", "gestión", "gestion"])
        has_cart = any(w in text for w in ["carrito", "cart", "compra", "tienda"])
        has_booking = any(w in text for w in ["cita", "reserva", "booking", "agend"])
        landing_only = any(w in text for w in ["landing", "informativ", "vitrina", "presentacion"])

        if has_payments and (has_inventory or has_admin):
            return "saas_completo"
        if has_cart and has_payments:
            return "saas_completo"
        if has_cart and not has_payments:
            return "ecommerce_basico"
        if has_booking:
            return "sistema_reservas"
        if landing_only and not has_payments:
            return "landing"
        # Use key_features count as complexity signal
        if ctx and len(ctx.key_features) >= 4:
            return "saas_completo"
        return "api_rest"

    def _decide_mobile(self, ctx, answers: dict) -> tuple:
        """Returns (needs_mobile: bool, mobile_type: str)."""
        if ctx and ctx.mobile_needed:
            # PWA if web-first, React Native if native needed
            mobile_signals = (ctx.mobile_reason + " ".join(
                ctx.typical_users)).lower()
            native_signals = ["notificacion", "camara", "gps", "offline", "nativo"]
            if any(s in mobile_signals for s in native_signals):
                return True, "react_native"
            return True, "pwa"

        # Check questionnaire answers
        answers_text = str(answers).lower()
        if any(w in answers_text for w in ["celular", "movil", "móvil", "app"]):
            return True, "pwa"

        return False, "none"

    def _refine_with_llm(self, task: str, ctx, answers: dict,
                          project_type: str, needs_mobile: bool,
                          mobile_type: str) -> ArchitectureDecision:
        """Use LLM to refine and add details to the decision."""
        ctx_str = ctx.to_context_string() if ctx else f"Dominio: {task}"
        answers_str = json.dumps(answers, ensure_ascii=False)[:500]

        prompt = f"""Tarea: {task}

Investigación del dominio:
{ctx_str}

Respuestas del cuestionario:
{answers_str}

Tipo de proyecto determinado: {project_type}
App móvil necesaria: {needs_mobile} ({mobile_type})

Genera una decisión de arquitectura detallada. Responde SOLO en JSON:
{{
  "database_schema_notes": "tablas principales que necesitará este proyecto",
  "security_plan": ["medida1", "medida2", "medida3"],
  "estimated_complexity": "low|medium|high",
  "estimated_hours": "rango en horas de desarrollo",
  "rationale": "explicación breve de por qué estas decisiones técnicas para este dominio"
}}"""

        try:
            result = self.pm.call(
                messages=[{"role": "user", "content": prompt}],
                system="Eres un arquitecto de software senior. Responde SOLO JSON válido.",
                model_hint="free",
                max_tokens=800,
                temperature=0.2,
            )
            import re
            text = result["content"].strip()
            text = re.sub(r'^```[\w]*\n?', '', text)
            text = re.sub(r'\n?```$', '', text)
            data = json.loads(text)
        except Exception as e:
            logger.warning(f"LLM refinement failed: {e}")
            data = {
                "database_schema_notes": "Tablas según el tipo de proyecto",
                "security_plan": ["HTTPS", "JWT auth", "Input validation"],
                "estimated_complexity": "medium",
                "estimated_hours": "40-60h",
                "rationale": "Stack estándar 2026 para este tipo de proyecto",
            }

        components = self.COMPONENT_MAP.get(project_type,
                                            self.COMPONENT_MAP["api_rest"]).copy()
        mobile_components = self.PWA_COMPONENTS.copy() if needs_mobile else []

        stack = {
            "backend": "FastAPI + Python 3.12",
            "frontend": "Next.js 15 + TypeScript + Tailwind + pnpm",
            "database": "PostgreSQL 16",
            "auth": "JWT / Supabase Auth",
            "deploy": "Docker Compose",
            "package_manager": "pnpm (87% menos disco vs npm)",
        }
        if needs_mobile and mobile_type == "pwa":
            stack["mobile"] = "PWA — Service Worker + Web Manifest"
        elif needs_mobile and mobile_type == "react_native":
            stack["mobile"] = "React Native + Expo (pnpm workspaces)"

        if ctx and ctx.recommended_stack:
            stack.update(ctx.recommended_stack)

        return ArchitectureDecision(
            project_type=project_type,
            stack=stack,
            components=components,
            needs_mobile=needs_mobile,
            mobile_type=mobile_type,
            mobile_components=mobile_components,
            database_schema_notes=data.get("database_schema_notes", ""),
            security_plan=data.get("security_plan", []),
            estimated_complexity=data.get("estimated_complexity", "medium"),
            estimated_hours=data.get("estimated_hours", "40-80h"),
            rationale=data.get("rationale", ""),
        )

    def _save(self, task: str, decision: ArchitectureDecision):
        from state_manager import _slugify
        slug = _slugify(task)
        out = Path(__file__).parent / "states" / f"architecture_{slug}.json"
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(decision.to_dict(), indent=2, ensure_ascii=False))
