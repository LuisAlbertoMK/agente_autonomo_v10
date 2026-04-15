"""
continuedev_config.py — Genera config de Continue.dev para VSCode/Windsurf
Usa el mismo Ollama local + mismas API keys que el agente
Sin costo adicional — misma infraestructura
"""
import os
import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

CONTINUE_CONFIG_PATHS = [
    Path.home() / ".continue" / "config.json",
    Path.home() / ".config" / "continue" / "config.json",
]


def _load_env():
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip())


_load_env()


def generate_config() -> dict:
    """Generate Continue.dev config using same providers as agent."""
    models = []
    tab_models = []
    embed_models = []

    # Ollama (local, zero cost)
    ollama_model = os.getenv("OLLAMA_MODEL", "qwen2.5:7b-instruct-q4_K_M")
    ollama_url   = os.getenv("OLLAMA_URL", "http://localhost:11434")
    models.append({
        "title": f"Ollama ({ollama_model})",
        "provider": "ollama",
        "model": ollama_model,
        "apiBase": ollama_url,
    })
    tab_models.append({
        "title": f"Ollama ({ollama_model})",
        "provider": "ollama",
        "model": ollama_model,
        "apiBase": ollama_url,
    })

    # Groq (free, fast)
    groq_key = os.getenv("GROQ_API_KEY", "")
    if groq_key:
        groq_model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        models.append({
            "title": f"Groq ({groq_model})",
            "provider": "groq",
            "model": groq_model,
            "apiKey": groq_key,
        })

    # Gemini (free tier)
    gemini_key = os.getenv("GEMINI_API_KEY", "")
    if gemini_key:
        models.append({
            "title": "Gemini Flash 2.0 (free)",
            "provider": "gemini",
            "model": "gemini-2.0-flash",
            "apiKey": gemini_key,
        })

    # Anthropic Haiku (best quality/price)
    anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
    if anthropic_key:
        models.append({
            "title": "Claude Haiku 4.5 (quality)",
            "provider": "anthropic",
            "model": "claude-haiku-4-5-20251001",
            "apiKey": anthropic_key,
        })

    config = {
        "models": models,
        "tabAutocompleteModel": tab_models[0] if tab_models else None,
        "embeddingsProvider": {
            "provider": "ollama",
            "model": "nomic-embed-text",
            "apiBase": ollama_url,
        },
        "contextProviders": [
            {"name": "code"},
            {"name": "docs"},
            {"name": "diff"},
            {"name": "terminal"},
            {"name": "problems"},
            {"name": "folder"},
            {"name": "codebase"},
        ],
        "slashCommands": [
            {"name": "edit", "description": "Edit selected code"},
            {"name": "comment", "description": "Add comments"},
            {"name": "tests", "description": "Write tests for selected code"},
            {"name": "share", "description": "Generate shareable URL"},
        ],
        "customCommands": [
            {
                "name": "explain",
                "prompt": "Explica este código en español, paso a paso.",
                "description": "Explicar código",
            },
            {
                "name": "security",
                "prompt": "Analiza este código buscando vulnerabilidades de seguridad (OWASP). Lista cada problema con severidad y cómo arreglarlo.",
                "description": "Auditoría de seguridad",
            },
            {
                "name": "optimize",
                "prompt": "Optimiza este código para mejor rendimiento y legibilidad. Mantén la funcionalidad exactamente igual.",
                "description": "Optimizar código",
            },
        ],
        "allowAnonymousTelemetry": False,
    }

    # Remove None values
    config = {k: v for k, v in config.items() if v is not None}
    return config


def install_config(config: dict = None, dry_run: bool = False) -> str:
    """Install Continue.dev config. Returns path where installed."""
    config = config or generate_config()

    # Find config directory
    config_path = None
    for path in CONTINUE_CONFIG_PATHS:
        if path.parent.exists():
            config_path = path
            break

    if not config_path:
        # Create default path
        config_path = CONTINUE_CONFIG_PATHS[0]
        if not dry_run:
            config_path.parent.mkdir(parents=True, exist_ok=True)

    if dry_run:
        print(f"\n[DRY RUN] Se instalaría en: {config_path}")
        print(json.dumps(config, indent=2, ensure_ascii=False)[:500] + "...")
        return str(config_path)

    config_path.write_text(json.dumps(config, indent=2, ensure_ascii=False))
    print(f"✅ Continue.dev config instalado en: {config_path}")
    print(f"   Modelos configurados: {len(config.get('models', []))}")
    for m in config.get("models", []):
        print(f"   - {m['title']}")

    return str(config_path)


def print_install_instructions():
    """Print how to install Continue.dev extension."""
    print("""
🔌 Continue.dev — Asistente de IA en VSCode/Windsurf

INSTALACIÓN (una vez):
  1. VSCode: Extensions → buscar "Continue" → instalar
  2. Windsurf: Extensions → buscar "Continue" → instalar

CONFIGURAR con las mismas APIs del agente:
  python continuedev_config.py --install

Esto genera ~/.continue/config.json con:
  - Ollama local (qwen2.5:7b) para autocompletar
  - Groq llama-3.3-70b para chat (gratis)
  - Gemini Flash para chat rápido (gratis)
  - Haiku para calidad máxima (si tienes key)

VENTAJA: mismos modelos, sin costo extra, misma calidad que el agente.

Si Ollama está corriendo, autocompletado funciona completamente offline.
""")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Continue.dev Config Generator")
    parser.add_argument("--install",      action="store_true", help="Instalar config")
    parser.add_argument("--dry-run",      action="store_true", help="Mostrar sin instalar")
    parser.add_argument("--instructions", action="store_true", help="Instrucciones de instalación")
    args = parser.parse_args()

    if args.instructions:
        print_install_instructions()
    elif args.install or args.dry_run:
        config = generate_config()
        install_config(config, dry_run=args.dry_run)
    else:
        print_install_instructions()
        config = generate_config()
        print(f"\nConfig generada ({len(config.get('models', []))} modelos):")
        for m in config.get("models", []):
            print(f"  - {m['title']}")
        print("\nPara instalar: python continuedev_config.py --install")
