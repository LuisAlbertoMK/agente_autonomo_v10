"""
questionnaire.py — Cuestionario interactivo de 4 secciones (~2 min)
Guarda respuestas en el estado de la tarea
"""
import sys
from typing import Optional


class Questionnaire:
    SECTIONS = [
        {
            "name": "🏢 Negocio",
            "questions": [
                ("business_name", "¿Cuál es el nombre del negocio/proyecto?"),
                ("business_type", "¿Qué tipo de negocio es? (tienda, servicio, app, etc.)"),
                ("target_users", "¿Quiénes son los usuarios principales?"),
            ]
        },
        {
            "name": "⚡ Funcionalidades",
            "questions": [
                ("main_features", "¿Cuáles son las 3 funcionalidades más importantes?"),
                ("payments", "¿Necesita pagos/cobros? (sí/no) ¿Con qué método?"),
                ("inventory", "¿Necesita manejo de inventario o productos? (sí/no)"),
                ("admin_panel", "¿Necesita panel de administración? (sí/no)"),
                ("bookings", "¿Necesita citas/reservas/calendario? (sí/no)"),
            ]
        },
        {
            "name": "🔧 Técnico",
            "questions": [
                ("preferred_stack", "¿Tienes preferencia de tecnología? (o escribe 'no importa')"),
                ("existing_data", "¿Tienes datos existentes que migrar? (sí/no, describe brevemente)"),
                ("integrations", "¿Necesita integrarse con algún servicio externo? (WhatsApp, email, etc.)"),
            ]
        },
        {
            "name": "🎯 Prioridad",
            "questions": [
                ("priority", "¿Qué es lo más importante: velocidad de entrega, calidad, o bajo costo?"),
                ("deadline", "¿Tienes una fecha límite? (o 'flexible')"),
                ("additional", "¿Algo más que deba saber del proyecto?"),
            ]
        },
    ]

    def __init__(self, task: str, prefilled: dict = None):
        self.task = task
        self.answers = prefilled or {}

    def run(self) -> dict:
        """Run interactive questionnaire. Returns answers dict."""
        print(f"\n{'='*60}")
        print(f"📋 Cuestionario para: {self.task}")
        print(f"{'='*60}")
        print("Responde brevemente. Enter para omitir.\n")

        for section in self.SECTIONS:
            print(f"\n{section['name']}")
            print("-" * 40)
            for key, question in section["questions"]:
                if key in self.answers:
                    print(f"  ✓ {question}")
                    print(f"    → {self.answers[key]}")
                    continue
                try:
                    answer = input(f"  {question}\n  → ").strip()
                    self.answers[key] = answer or "(no especificado)"
                except (KeyboardInterrupt, EOFError):
                    self.answers[key] = "(no especificado)"

        print(f"\n✅ Cuestionario completado.\n")
        return self.answers

    # Business types that imply a full management system (SaaS)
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
        "renta", "alquiler", "rental",
    ]

    def run_from_task(self, brief=None) -> dict:
        """
        Extract answers from the task description + brief automatically.
        Used when task has enough context to skip interactive mode.
        """
        task_lower = self.task.lower()

        # Merge brief info into the text for better keyword matching
        extra_text = ""
        if brief:
            if hasattr(brief, 'optimized_task') and brief.optimized_task:
                extra_text += " " + brief.optimized_task
            if hasattr(brief, 'implicit_features') and brief.implicit_features:
                extra_text += " " + " ".join(brief.implicit_features)
            if hasattr(brief, 'explicit_features') and brief.explicit_features:
                extra_text += " " + " ".join(brief.explicit_features)
            if hasattr(brief, 'business_description') and brief.business_description:
                extra_text += " " + brief.business_description
        combined = (task_lower + " " + extra_text).lower()

        # Detect if it's a management system (most common real-world case)
        is_management = any(w in combined for w in self.MANAGEMENT_KEYWORDS)

        # Auto-detect answers
        self.answers.setdefault("business_name", self.task)
        self.answers.setdefault("business_type",
            "tienda" if any(w in combined for w in ["tienda", "store", "shop", "ecommerce"]) else
            "servicio" if any(w in combined for w in ["servicio", "service"]) else
            "sistema de gestión" if is_management else
            "sistema"
        )
        self.answers.setdefault("payments",
            "sí — MercadoPago" if any(w in combined for w in [
                "pago", "payment", "cobro", "factur", "caja", "cobr",
                "precio", "tarifa", "venta", "ingreso"
            ]) or is_management else "no"
        )
        self.answers.setdefault("inventory",
            "sí" if any(w in combined for w in [
                "inventario", "stock", "producto", "catalog", "equipo",
                "pc", "computador", "impresora", "máquina", "maquina"
            ]) or is_management else "no"
        )
        self.answers.setdefault("admin_panel",
            "sí" if any(w in combined for w in [
                "admin", "panel", "gestion", "gestión", "dashboard",
                "reportes", "control", "administra"
            ]) or is_management else "no"
        )
        self.answers.setdefault("bookings",
            "sí" if any(w in combined for w in [
                "cita", "reserva", "booking", "appointment", "agend",
                "turno", "horario", "sesion", "sesión", "tiempo"
            ]) else "no"
        )
        self.answers.setdefault("priority", "calidad")
        self.answers.setdefault("deadline", "flexible")

        # Add implicit features from brief as additional context
        additional_parts = []
        if brief and hasattr(brief, 'implicit_features') and brief.implicit_features:
            additional_parts.append("Funciones implícitas: " + ", ".join(brief.implicit_features))
        if brief and hasattr(brief, 'user_types') and brief.user_types:
            additional_parts.append("Usuarios: " + ", ".join(brief.user_types))
        self.answers.setdefault("additional", "; ".join(additional_parts) if additional_parts else "")

        return self.answers

    def summary(self) -> str:
        """Returns a readable summary of answers for the LLM context."""
        lines = [f"Proyecto: {self.task}\n"]
        for section in self.SECTIONS:
            lines.append(f"\n{section['name']}:")
            for key, question in section["questions"]:
                if key in self.answers:
                    lines.append(f"  {question}: {self.answers[key]}")
        return "\n".join(lines)
