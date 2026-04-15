"""
prompt_optimizer.py — Fase 0: Optimizador de prompts del usuario
"un control de ciber" → brief de ingeniería detallado → research → flujo completo
Sin DSPy (costo prohibitivo para plan gratis) — optimización LLM + búsqueda
"""
import re
import json
import logging
from pathlib import Path
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

OPTIMIZER_SYSTEM = """Eres un analista de requerimientos senior y arquitecto de software.
Tu trabajo es tomar una descripción vaga o informal de un proyecto y convertirla en
un brief de ingeniería preciso, completo y accionable.

PROCESO:
1. Infiere el negocio real detrás de la descripción
2. Identifica todas las funcionalidades implícitas (no solo las mencionadas)
3. Determina el tipo de usuario y sus necesidades reales
4. Propón el stack técnico óptimo para el contexto
5. Estima la complejidad real

EJEMPLOS:
- "un control de ciber" → Sistema de gestión de ciber café: control de tiempo por PC,
  cobro por hora/fracción, impresiones con costo por página, ventas de snacks/bebidas,
  reportes de ingresos, control de turno del operador
- "tienda online" → E-commerce con catálogo, carrito, pagos, inventario, panel admin,
  emails de confirmación, tracking de pedidos

Responde SOLO en JSON válido."""


@dataclass
class OptimizedBrief:
    original_input: str
    optimized_task: str              # Enhanced task description
    project_name: str                # Clean project name
    business_description: str        # What this business does
    explicit_features: list          # Features user mentioned
    implicit_features: list          # Features user didn't mention but needs
    user_types: list                 # Who will use this system
    suggested_integrations: list     # APIs/services to integrate
    complexity: str                  # "simple" | "medium" | "complex"
    estimated_screens: int           # UI screens/pages
    estimated_modules: int           # Backend modules
    key_questions: list              # Things to ask the client
    pnpm_relevant: bool = True       # Always use pnpm for Node projects
    optimization_notes: str = ""


class PromptOptimizer:
    # Common domain expansions (offline fallback)
    DOMAIN_EXPANSIONS = {
        "ciber": "ciber café control de tiempo PCs cobros impresiones",
        "veterinaria": "clínica veterinaria mascotas citas vacunas historial médico",
        "restaurante": "restaurante comandas mesas cocina caja delivery",
        "gimnasio": "gym membresías rutinas entrenadores asistencia pagos",
        "tienda": "tienda productos inventario ventas caja reportes",
        "farmacia": "farmacia medicamentos recetas stock vencimientos",
        "hotel": "hotel reservaciones habitaciones huéspedes check-in facturación",
        "colegio": "escuela estudiantes calificaciones asistencia padres",
        "taller": "taller mecánico vehículos reparaciones presupuestos",
        "salon": "salón de belleza citas servicios estilistas clientes",
        "lavandería": "lavandería prendas órdenes entrega pickup pagos",
        "parking": "estacionamiento lugares tiempos cobros control acceso",
    }

    def __init__(self, platform_manager, search_manager=None):
        self.pm = platform_manager
        self.sm = search_manager

    def _quick_expand(self, user_input: str) -> str:
        """Fast offline expansion using domain dictionary."""
        lower = user_input.lower()
        expansions = []
        for key, expansion in self.DOMAIN_EXPANSIONS.items():
            if key in lower:
                expansions.append(expansion)
        if expansions:
            return user_input + " — contexto: " + " / ".join(expansions)
        return user_input

    def _search_domain(self, task: str) -> str:
        """Search web for domain context."""
        if not self.sm:
            return ""
        # Extract main domain keyword
        words = [w for w in task.lower().split()
                 if len(w) > 3 and w not in
                 ("para", "una", "con", "que", "como", "sistema", "control",
                  "crear", "hacer", "quiero", "necesito", "tiene", "debe")]
        if not words:
            return ""
        domain = words[0]
        try:
            results = self.sm.search(
                f"sistema software {domain} funcionalidades requerimientos 2026",
                num_results=3
            )
            if results:
                return "\n".join(f"- {r.snippet[:200]}" for r in results[:3])
        except Exception as e:
            logger.debug(f"Domain search failed: {e}")
        return ""

    def optimize(self, user_input: str) -> OptimizedBrief:
        """
        Convert vague user input → detailed engineering brief.
        This is the FIRST thing that runs before any other phase.
        """
        print(f"\n  🎯 Optimizando: '{user_input}'")
        print(f"  ✨ Expansión → brief de ingeniería...")

        # Quick expansion
        expanded = self._quick_expand(user_input)

        # Web context
        web_context = self._search_domain(user_input)
        web_section = f"\nContexto de internet:\n{web_context}" if web_context else ""

        prompt = f"""El usuario quiere: "{user_input}"

Expansión inicial: {expanded}
{web_section}

Genera un brief de ingeniería completo. Responde SOLO en JSON:
{{
  "optimized_task": "descripción completa y detallada del proyecto (3-5 líneas)",
  "project_name": "nombre corto para el directorio (sin espacios, en español)",
  "business_description": "qué hace este negocio en una oración",
  "explicit_features": ["funcionalidades mencionadas por el usuario"],
  "implicit_features": [
    "funcionalidades que el usuario NO mencionó pero definitivamente necesita",
    "ejemplo: si pide 'control de ciber' implica: reportes de caja, historial de uso, múltiples operadores",
    "agregar 5-10 implícitas reales para este dominio"
  ],
  "user_types": ["operador", "administrador", "cliente"],
  "suggested_integrations": ["servicios externos útiles para este negocio"],
  "complexity": "simple|medium|complex",
  "estimated_screens": 8,
  "estimated_modules": 6,
  "key_questions": [
    "¿Cuántas PCs o puestos de trabajo?",
    "¿Necesita reportes para contabilidad?",
    "otras preguntas importantes específicas para este dominio"
  ],
  "optimization_notes": "qué se inferió y por qué"
}}"""

        try:
            result = self.pm.call(
                messages=[{"role": "user", "content": prompt}],
                system=OPTIMIZER_SYSTEM,
                model_hint="free",
                max_tokens=1500,
                temperature=0.3,
            )
            text = result["content"].strip()
            text = re.sub(r'^```[\w]*\n?', '', text)
            text = re.sub(r'\n?```$', '', text)
            data = json.loads(text)

            brief = OptimizedBrief(
                original_input=user_input,
                optimized_task=data.get("optimized_task", user_input),
                project_name=data.get("project_name", "proyecto"),
                business_description=data.get("business_description", ""),
                explicit_features=data.get("explicit_features", []),
                implicit_features=data.get("implicit_features", []),
                user_types=data.get("user_types", []),
                suggested_integrations=data.get("suggested_integrations", []),
                complexity=data.get("complexity", "medium"),
                estimated_screens=data.get("estimated_screens", 6),
                estimated_modules=data.get("estimated_modules", 5),
                key_questions=data.get("key_questions", []),
                optimization_notes=data.get("optimization_notes", ""),
            )

        except (json.JSONDecodeError, Exception) as e:
            logger.warning(f"Optimizer LLM failed: {e} — using expanded input")
            brief = OptimizedBrief(
                original_input=user_input,
                optimized_task=expanded,
                project_name=re.sub(r'\W+', '_', user_input.lower())[:20],
                business_description=user_input,
                explicit_features=[user_input],
                implicit_features=["Panel de administración", "Reportes de ingresos",
                                    "Gestión de usuarios", "Historial de operaciones"],
                user_types=["Administrador", "Operador"],
                suggested_integrations=[],
                complexity="medium",
                estimated_screens=6,
                estimated_modules=5,
                key_questions=[],
            )

        # Print brief summary
        print(f"\n  📋 Brief generado:")
        print(f"  Proyecto: {brief.project_name}")
        print(f"  Complejidad: {brief.complexity} ({brief.estimated_screens} pantallas, {brief.estimated_modules} módulos)")
        print(f"  Funciones implícitas detectadas: {len(brief.implicit_features)}")
        if brief.implicit_features:
            for f in brief.implicit_features[:3]:
                print(f"    + {f}")
            if len(brief.implicit_features) > 3:
                print(f"    + ... {len(brief.implicit_features)-3} más")

        return brief

    def brief_to_questionnaire_context(self, brief: OptimizedBrief) -> str:
        """Convert brief to context string for questionnaire enrichment."""
        all_features = brief.explicit_features + brief.implicit_features
        return (
            f"Proyecto: {brief.optimized_task}\n"
            f"Descripción: {brief.business_description}\n"
            f"Funcionalidades detectadas ({len(all_features)}):\n"
            + "\n".join(f"  - {f}" for f in all_features[:15])
            + f"\nUsuarios: {', '.join(brief.user_types)}"
            + (f"\nIntegraciones sugeridas: {', '.join(brief.suggested_integrations)}"
               if brief.suggested_integrations else "")
        )

    def save(self, brief: OptimizedBrief, state_dir: Path):
        """Persist brief to disk."""
        state_dir.mkdir(exist_ok=True)
        out = state_dir / f"brief_{brief.project_name}.json"
        out.write_text(json.dumps(brief.__dict__, indent=2, ensure_ascii=False))
