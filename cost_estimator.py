"""
cost_estimator.py — Estimación de costo ANTES de generar
Muestra: tokens estimados, tiempo estimado, costo en $ y valor comercial
El usuario aprueba antes de que el agente gaste tokens
"""
import os
import time
import logging
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# Token costs per 1M tokens (March 2026)
COSTS_PER_1M = {
    "groq":      0.00,    # Free
    "gemini":    0.075,   # Flash
    "anthropic": 0.25,    # Haiku input
    "openai":    0.15,    # gpt-4o-mini input
    "ollama":    0.00,    # Free local
}

# Tokens per file by type
TOKENS_BY_FILE_TYPE = {
    ".sql":  2500,
    ".py":   2200,
    ".tsx":  2000,
    ".ts":   1800,
    ".json": 800,
    ".yml":  600,
    ".md":   1000,
    ".sh":   500,
}


@dataclass
class CostEstimate:
    # Project info
    project_type: str
    num_components: int
    # Token estimates
    total_tokens: int
    generation_tokens: int
    review_tokens: int      # reflexion + security
    # Cost estimates
    cost_usd_free: float    # with Groq/Gemini
    cost_usd_paid: float    # with Anthropic Haiku
    # Time estimates
    time_min_free: int      # minutes with free providers
    time_min_ollama: int    # minutes with Ollama local
    # Commercial value
    commercial_low: int
    commercial_high: int
    commercial_maintenance: int
    # Breakdown
    phases: list = field(default_factory=list)
    # Status
    provider_available: list = field(default_factory=list)
    free_is_possible: bool = True


class CostEstimator:
    # Avg tokens per file by complexity
    COMPLEXITY_MULTIPLIERS = {
        "simple": 0.7,
        "medium": 1.0,
        "complex": 1.4,
    }

    # Commercial value by project type (USD)
    COMMERCIAL_VALUES = {
        "SaaS Completo":       (1200, 2500, 180),
        "Sistema de Reservas": (800,  1800, 120),
        "E-commerce Básico":   (600,  1400, 100),
        "API REST":            (400,  900,  70),
        "Landing Page":        (200,  500,  35),
        "Sistema Gestión":     (700,  1500, 110),
        "Control/Gestión":     (600,  1400, 100),
    }

    def __init__(self, platform_manager):
        self.pm = platform_manager

    def estimate(self, solution, brief=None, complexity: str = "medium") -> CostEstimate:
        """Generate pre-project cost estimate."""
        components = getattr(solution, 'components', []) + getattr(solution, 'mobile_components', [])
        project_type = getattr(solution, 'project_type', 'Proyecto')

        # Token estimation
        mult = self.COMPLEXITY_MULTIPLIERS.get(complexity, 1.0)
        gen_tokens = 0
        for comp in components:
            ext = Path(comp).suffix
            base = TOKENS_BY_FILE_TYPE.get(ext, 1500)
            gen_tokens += int(base * mult)

        review_tokens = int(gen_tokens * 0.3)  # reflexion + security overhead
        total_tokens = gen_tokens + review_tokens

        # Cost calculation
        available = self.pm.available_providers() if self.pm else []
        free_providers = [p for p in available if p in ("groq", "gemini", "ollama")]
        paid_providers = [p for p in available if p in ("anthropic", "openai")]

        cost_free = 0.0  # Groq/Gemini = $0
        cost_paid = (total_tokens / 1_000_000) * COSTS_PER_1M.get("anthropic", 0.25)

        # Time estimation (seconds per 1K tokens)
        SPK = {"groq": 0.5, "gemini": 0.8, "anthropic": 1.2, "ollama": 15}
        primary_provider = available[0] if available else "groq"
        seconds_per_1k = SPK.get(primary_provider, 1.0)
        time_min_free = max(1, int((total_tokens / 1000) * seconds_per_1k / 60))
        time_min_ollama = max(5, int((total_tokens / 1000) * SPK["ollama"] / 60))

        # Commercial value
        commercial = self.COMMERCIAL_VALUES.get(project_type)
        if not commercial:
            # Fuzzy match
            for key, val in self.COMMERCIAL_VALUES.items():
                if any(w in project_type.lower() for w in key.lower().split()):
                    commercial = val
                    break
            commercial = commercial or (600, 1400, 100)

        # Build phases breakdown
        phases = [
            {"phase": "Investigación (web)", "tokens": 0, "time": "1-2 min"},
            {"phase": f"Generación ({len(components)} archivos)", "tokens": gen_tokens, "time": f"~{time_min_free} min"},
            {"phase": "Code Review + OWASP", "tokens": review_tokens, "time": "~2 min"},
            {"phase": "Tests E2E", "tokens": 0, "time": "~1 min"},
            {"phase": "Documentación final", "tokens": 500, "time": "~1 min"},
        ]

        return CostEstimate(
            project_type=project_type,
            num_components=len(components),
            total_tokens=total_tokens,
            generation_tokens=gen_tokens,
            review_tokens=review_tokens,
            cost_usd_free=cost_free,
            cost_usd_paid=round(cost_paid, 3),
            time_min_free=time_min_free,
            time_min_ollama=time_min_ollama,
            commercial_low=commercial[0],
            commercial_high=commercial[1],
            commercial_maintenance=commercial[2],
            phases=phases,
            provider_available=available,
            free_is_possible=len(free_providers) > 0,
        )

    def print_estimate(self, est: CostEstimate):
        """Print formatted estimate to console."""
        sep = "─" * 55
        print(f"\n  {sep}")
        print(f"  💰 ESTIMACIÓN PRE-PROYECTO")
        print(f"  {sep}")
        print(f"  Tipo:        {est.project_type}")
        print(f"  Archivos:    {est.num_components}")
        print(f"  Tokens:      ~{est.total_tokens:,}")
        print()
        print(f"  COSTO:")
        if est.free_is_possible:
            print(f"    Con Groq/Gemini: $0.00 (gratis)")
        print(f"    Con Haiku:       ${est.cost_usd_paid:.3f} USD")
        print()
        print(f"  TIEMPO ESTIMADO:")
        print(f"    Con API cloud:   ~{est.time_min_free} min")
        print(f"    Con Ollama:      ~{est.time_min_ollama} min")
        print()
        print(f"  VALOR COMERCIAL DEL PROYECTO:")
        print(f"    Precio:      ${est.commercial_low:,} – ${est.commercial_high:,} USD")
        print(f"    Mantenimiento: ${est.commercial_maintenance:,}/mes")
        print()
        print(f"  Proveedores disponibles: {', '.join(est.provider_available) or 'ninguno'}")
        print(f"  {sep}")

    def request_approval(self, est: CostEstimate, interactive: bool = True) -> bool:
        """Show estimate and ask for approval. Returns True if approved."""
        import sys
        self.print_estimate(est)

        if not interactive or not sys.stdin.isatty():
            print(f"  [Auto-aprobado — modo no-interactivo]\n")
            return True

        try:
            answer = input("  ¿Proceder con la generación? [S/n]: ").strip().lower()
            return answer != 'n'
        except (EOFError, KeyboardInterrupt):
            return True
