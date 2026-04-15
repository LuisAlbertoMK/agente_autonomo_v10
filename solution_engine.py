"""
solution_engine.py — Matriz de decisión de stack tecnológico
Determina el tipo de proyecto y estima costo antes de generar
"""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ProjectSolution:
    project_type: str
    stack: str
    components: list
    estimated_tokens: int
    estimated_cost_usd: float
    description: str
    stack_detail: dict = field(default_factory=dict)


# Token estimates per component (conservative)
TOKEN_PER_COMPONENT = 1800
COST_PER_1K_TOKENS = 0.0002  # Groq/Gemini free tier ~$0


STACKS = {
    "saas_completo": ProjectSolution(
        project_type="SaaS Completo",
        stack="FastAPI + Next.js 15 + PostgreSQL + Docker",
        components=[
            "database/schema.sql",
            "backend/main.py",
            "backend/models.py",
            "backend/config.py",
            "backend/routes/auth.py",
            "backend/routes/products.py",
            "backend/routes/orders.py",
            "backend/routes/payments.py",
            "backend/routes/admin.py",
            "backend/Dockerfile",
            "backend/requirements.txt",
            "frontend/package.json",
            "frontend/src/app/page.tsx",
            "frontend/src/app/admin/page.tsx",
            "frontend/src/app/checkout/page.tsx",
            "frontend/Dockerfile",
            "docker-compose.yml",
            ".env.example",
            ".gitignore",
            "README.md",
        ],
        estimated_tokens=20 * TOKEN_PER_COMPONENT,
        estimated_cost_usd=0.0,
        description="SaaS con pagos, inventario, panel admin, autenticación completa",
        stack_detail={
            "backend": "FastAPI + Python 3.12",
            "frontend": "Next.js 15 + TypeScript + Tailwind",
            "database": "PostgreSQL + Supabase",
            "auth": "Supabase Auth / JWT",
            "payments": "MercadoPago",
            "deploy": "Docker Compose",
        }
    ),
    "ecommerce_basico": ProjectSolution(
        project_type="E-commerce Básico",
        stack="FastAPI + Next.js + PostgreSQL + Docker",
        components=[
            "database/schema.sql",
            "backend/main.py",
            "backend/models.py",
            "backend/routes/products.py",
            "backend/routes/cart.py",
            "backend/Dockerfile",
            "backend/requirements.txt",
            "frontend/package.json",
            "frontend/src/app/page.tsx",
            "frontend/src/app/cart/page.tsx",
            "frontend/Dockerfile",
            "docker-compose.yml",
            ".env.example",
            "README.md",
        ],
        estimated_tokens=14 * TOKEN_PER_COMPONENT,
        estimated_cost_usd=0.0,
        description="Catálogo de productos, carrito de compras, sin pasarela de pagos",
    ),
    "sistema_reservas": ProjectSolution(
        project_type="Sistema de Reservas",
        stack="FastAPI + Next.js + PostgreSQL + Docker",
        components=[
            "database/schema.sql",
            "backend/main.py",
            "backend/models.py",
            "backend/routes/auth.py",
            "backend/routes/appointments.py",
            "backend/routes/availability.py",
            "backend/Dockerfile",
            "backend/requirements.txt",
            "frontend/package.json",
            "frontend/src/app/page.tsx",
            "frontend/src/app/book/page.tsx",
            "frontend/src/app/dashboard/page.tsx",
            "frontend/Dockerfile",
            "docker-compose.yml",
            ".env.example",
            "README.md",
        ],
        estimated_tokens=15 * TOKEN_PER_COMPONENT,
        estimated_cost_usd=0.0,
        description="Citas, disponibilidad, calendario, notificaciones",
    ),
    "landing": ProjectSolution(
        project_type="Landing Page",
        stack="Astro + Tailwind CSS (gratis)",
        components=[
            "package.json",
            "astro.config.mjs",
            "src/pages/index.astro",
            "src/components/Hero.astro",
            "src/components/Features.astro",
            "src/components/Contact.astro",
            "src/styles/global.css",
            "README.md",
        ],
        estimated_tokens=8 * TOKEN_PER_COMPONENT,
        estimated_cost_usd=0.0,
        description="Presencia digital profesional, optimizada para SEO, sin backend",
    ),
    "sistema_gestion": ProjectSolution(
        project_type="Sistema de Gestión",
        stack="FastAPI + Next.js 15 + PostgreSQL + Docker",
        components=[
            "database/schema.sql",
            "database/seeds.sql",
            "backend/main.py",
            "backend/config.py",
            "backend/models.py",
            "backend/schemas.py",
            "backend/database.py",
            "backend/routes/auth.py",
            "backend/routes/users.py",
            "backend/routes/inventory.py",
            "backend/routes/billing.py",
            "backend/routes/reports.py",
            "backend/routes/dashboard.py",
            "backend/services/auth_service.py",
            "backend/services/billing_service.py",
            "backend/middleware/auth_middleware.py",
            "backend/Dockerfile",
            "backend/requirements.txt",
            "frontend/package.json",
            "frontend/src/app/layout.tsx",
            "frontend/src/app/page.tsx",
            "frontend/src/app/login/page.tsx",
            "frontend/src/app/dashboard/page.tsx",
            "frontend/src/app/inventory/page.tsx",
            "frontend/src/app/billing/page.tsx",
            "frontend/src/app/reports/page.tsx",
            "frontend/src/app/users/page.tsx",
            "frontend/src/components/Sidebar.tsx",
            "frontend/src/components/DataTable.tsx",
            "frontend/src/lib/api.ts",
            "frontend/Dockerfile",
            "frontend/tailwind.config.ts",
            "tests/test_api.py",
            "tests/test_auth.py",
            "docker-compose.yml",
            ".env.example",
            ".gitignore",
            "README.md",
            "DEPLOYMENT.md",
        ],
        estimated_tokens=40 * TOKEN_PER_COMPONENT,
        estimated_cost_usd=0.0,
        description="Sistema de gestión con inventario, facturación, reportes, usuarios con roles, panel admin completo",
        stack_detail={
            "backend": "FastAPI + Python 3.12 + SQLAlchemy",
            "frontend": "Next.js 15 + TypeScript + Tailwind + shadcn/ui",
            "database": "PostgreSQL 16 + seeds iniciales",
            "auth": "JWT + bcrypt + roles (admin/operador/cliente)",
            "deploy": "Docker Compose (backend + frontend + postgres)",
        }
    ),
    "api_rest": ProjectSolution(
        project_type="API REST",
        stack="FastAPI + PostgreSQL + Docker",
        components=[
            "database/schema.sql",
            "database/seeds.sql",
            "main.py",
            "models.py",
            "schemas.py",
            "database.py",
            "config.py",
            "routes/api.py",
            "routes/auth.py",
            "tests/test_api.py",
            "Dockerfile",
            "requirements.txt",
            "docker-compose.yml",
            ".env.example",
            ".gitignore",
            "README.md",
        ],
        estimated_tokens=16 * TOKEN_PER_COMPONENT,
        estimated_cost_usd=0.0,
        description="API REST con CRUD completo, autenticación JWT, docs automáticas, seeds y tests",
        stack_detail={
            "backend": "FastAPI + Python 3.12 + SQLAlchemy",
            "database": "PostgreSQL 16",
            "auth": "JWT + bcrypt",
            "deploy": "Docker Compose",
        }
    ),
}


MANAGEMENT_KEYWORDS = [
    "ciber", "cyber", "café", "cafe", "veterinari", "clinic", "clínic",
    "gym", "gimnasio", "hotel", "hostal", "restaurante", "restaurant",
    "farmacia", "pharmacy", "taller", "garage", "lavanderi", "laundry",
    "consultorio", "dentist", "optica", "óptica", "peluquer", "salon",
    "barberi", "escuela", "school", "academia", "guarderi", "parking",
    "estacionamiento", "hospital", "laboratorio", "library", "bibliotec",
    "panaderi", "bakery", "cafeteria", "bar", "club", "spa",
    "inmobiliari", "real estate", "agencia", "agency", "florist",
    "vivero", "ferreteria", "hardware", "papeleri", "copias",
    "renta", "alquiler", "rental", "sistema de gestión",
]


def determine_solution(answers: dict) -> ProjectSolution:
    """
    Decide the project type from questionnaire answers.
    Priority order: management system > SaaS > e-commerce > reservas > API > landing
    """
    text = " ".join(str(v) for v in answers.values()).lower()

    # Detect management system (most common real-world case)
    is_management = any(w in text for w in MANAGEMENT_KEYWORDS)

    # Detect payments — but exclude "sin pagos" (without payments)
    has_payments = (
        any(w in text for w in ["payment", "mercadopago", "stripe", "suscripcion"]) or
        (any(w in text for w in ["pago", "cobro", "factur", "caja", "cobr",
                                  "precio", "tarifa", "venta", "ingreso"])
         and "sin pago" not in text and "no pago" not in text)
    )
    has_inventory = any(w in text for w in ["inventario", "stock", "producto", "catalog",
                                             "equipo", "pc", "computador", "impresora"])
    has_admin = any(w in text for w in ["admin", "panel", "dashboard", "gestion", "gestión",
                                         "control", "reportes", "administra"])
    has_cart = any(w in text for w in ["carrito", "cart", "compra", "tienda"])
    has_booking = any(w in text for w in ["cita", "reserva", "agend", "booking", "appointment"])
    has_digital_only = any(w in text for w in ["landing", "presentacion", "vitrina", "informativ"])

    # Decision matrix — order matters
    # 1. Management systems (ciber café, veterinaria, gym, etc.)
    if is_management:
        return STACKS["sistema_gestion"]
    # 2. Full SaaS with payments + inventory/admin
    if has_payments and (has_inventory or has_admin or "historial" in text):
        return STACKS["saas_completo"]
    if has_cart and has_payments and has_inventory:
        return STACKS["saas_completo"]
    # 3. E-commerce without payments
    if has_cart and not has_payments:
        return STACKS["ecommerce_basico"]
    # 4. Booking/reservation system
    if has_booking:
        return STACKS["sistema_reservas"]
    # 5. Management-like signals from features
    if has_admin and (has_inventory or has_payments):
        return STACKS["sistema_gestion"]
    # 6. Landing page (only if explicitly simple)
    if has_digital_only and not has_payments and not has_cart and not has_admin:
        return STACKS["landing"]
    # 7. API REST
    if any(w in text for w in ["api", "backend", "base de datos", "database", "crud"]):
        return STACKS["api_rest"]

    # Fallback: sistema_gestion if complex enough, landing if truly simple
    word_count = len(text.split())
    if word_count > 30 or has_payments or has_admin or has_inventory:
        return STACKS["sistema_gestion"]
    return STACKS["landing"]


def estimate_cost(solution: ProjectSolution, provider: str = "groq") -> str:
    """Returns human-readable cost estimate."""
    n = len(solution.components)
    tokens = solution.estimated_tokens

    if provider in ("groq", "gemini", "ollama"):
        cost_str = "$0.00 (gratis)"
    elif provider == "anthropic":
        cost = (tokens / 1000) * 0.00025
        cost_str = f"~${cost:.3f} USD (Haiku)"
    else:
        cost = (tokens / 1000) * COST_PER_1K_TOKENS
        cost_str = f"~${cost:.3f} USD"

    return (
        f"📦 Tipo: {solution.project_type}\n"
        f"⚙️  Stack: {solution.stack}\n"
        f"📄 Componentes: {n} archivos\n"
        f"🔢 Tokens estimados: ~{tokens:,}\n"
        f"💰 Costo estimado: {cost_str}\n"
    )
