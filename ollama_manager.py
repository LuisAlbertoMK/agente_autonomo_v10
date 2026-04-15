"""
ollama_manager.py — Gestión inteligente de Ollama
Auto-start · Detecta espacio en disco · Descarga el mejor modelo que cabe
Ejecutado automáticamente al inicio de agent_runner.py
"""
import os
import json
import time
import logging
import subprocess
import threading
import urllib.request
from pathlib import Path

logger = logging.getLogger(__name__)

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")

# Models ordered by quality, with disk requirements
RECOMMENDED_MODELS = [
    {
        "name": "qwen2.5:7b-instruct-q4_K_M",
        "size_gb": 4.5,
        "speed": "medium",
        "quality": "high",
        "ram_gb": 5.5,
        "description": "Equilibrio ideal calidad/tamaño — RECOMENDADO",
    },
    {
        "name": "qwen2.5-coder:7b",
        "size_gb": 4.5,
        "speed": "medium",
        "quality": "high",
        "ram_gb": 5.5,
        "description": "Especializado en código — mejor para generación",
    },
    {
        "name": "llama3.2:3b",
        "size_gb": 2.0,
        "speed": "fast",
        "quality": "medium",
        "ram_gb": 3.0,
        "description": "Muy rápido · menos calidad — para pruebas rápidas",
    },
    {
        "name": "gemma2:2b",
        "size_gb": 1.6,
        "speed": "fast",
        "quality": "medium",
        "ram_gb": 2.5,
        "description": "Compacto · corre en 8GB RAM sin problemas",
    },
    {
        "name": "phi3.5:mini",
        "size_gb": 2.2,
        "speed": "fast",
        "quality": "medium",
        "ram_gb": 3.0,
        "description": "Microsoft Phi3.5 · sorprendentemente bueno para su tamaño",
    },
    {
        "name": "deepseek-coder-v2:16b-lite-instruct-q4_K_M",
        "size_gb": 9.1,
        "speed": "slow",
        "quality": "very_high",
        "ram_gb": 10.0,
        "description": "Máxima calidad de código · requiere 10GB+ RAM",
    },
]

# Minimum free disk to keep after download
DISK_BUFFER_GB = 3.0
# Minimum free RAM to keep
RAM_BUFFER_GB = 2.0


def _get_disk_free_gb(path: str = "/") -> float:
    import shutil
    stat = shutil.disk_usage(path)
    return stat.free / (1024 ** 3)


def _get_ram_free_gb() -> float:
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if "MemAvailable" in line:
                    kb = int(line.split()[1])
                    return kb / (1024 ** 2)
    except Exception:
        pass
    return 8.0  # Assume plenty if can't read


def is_running() -> bool:
    try:
        req = urllib.request.Request(f"{OLLAMA_URL}/api/tags",
                                     headers={"User-Agent": "AgentAutonomo/5.0"})
        with urllib.request.urlopen(req, timeout=3):
            return True
    except Exception:
        return False


def get_installed_models() -> list:
    try:
        req = urllib.request.Request(f"{OLLAMA_URL}/api/tags",
                                     headers={"User-Agent": "AgentAutonomo/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read())
            return [m["name"] for m in data.get("models", [])]
    except Exception:
        return []


def start_ollama() -> bool:
    """Start Ollama server if not running."""
    if is_running():
        return True

    logger.info("🤖 Iniciando Ollama...")
    print("  🤖 Iniciando Ollama...", end=" ")

    try:
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # Wait up to 10s for it to be ready
        for _ in range(20):
            time.sleep(0.5)
            if is_running():
                print("✅ listo")
                return True
        print("⚠️ timeout")
        return False
    except FileNotFoundError:
        print("❌ Ollama no instalado")
        print("  Instalar: curl -fsSL https://ollama.ai/install.sh | sh")
        return False


def get_best_model_for_system() -> dict | None:
    """Return the best model that fits current disk + RAM."""
    disk_free = _get_disk_free_gb()
    ram_free = _get_ram_free_gb()

    installed = get_installed_models()
    installed_names = set(m.split(":")[0] for m in installed)

    # First: check if configured model is installed
    configured = os.getenv("OLLAMA_MODEL", "")
    if configured and any(configured in m for m in installed):
        return {"name": configured, "already_installed": True}

    # Find best model that fits
    for model in RECOMMENDED_MODELS:
        model_base = model["name"].split(":")[0]
        if model_base in installed_names:
            return {**model, "already_installed": True}

    # Find best model we could download
    for model in RECOMMENDED_MODELS:
        needed_disk = model["size_gb"] + DISK_BUFFER_GB
        needed_ram = model["ram_gb"] + RAM_BUFFER_GB
        if disk_free >= needed_disk and ram_free >= needed_ram:
            return {**model, "already_installed": False,
                    "disk_free_gb": disk_free, "ram_free_gb": ram_free}

    return None


def download_model(model_name: str) -> bool:
    """Pull a model from Ollama registry."""
    print(f"  📥 Descargando {model_name} (puede tardar varios minutos)...")
    logger.info(f"Pulling Ollama model: {model_name}")

    try:
        result = subprocess.run(
            ["ollama", "pull", model_name],
            capture_output=False,  # Show progress
            timeout=1800,  # 30 min max
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        print(f"  ⏱️ Timeout descargando {model_name}")
        return False
    except Exception as e:
        print(f"  ❌ Error: {e}")
        return False


def ensure_model(auto_download: bool = True) -> dict:
    """
    Ensure a good Ollama model is available.
    Returns status dict with active_model and recommendations.
    """
    disk_free = _get_disk_free_gb()
    ram_free = _get_ram_free_gb()

    status = {
        "ollama_running": False,
        "active_model": None,
        "installed_models": [],
        "disk_free_gb": round(disk_free, 1),
        "ram_free_gb": round(ram_free, 1),
        "recommendations": [],
        "downloaded": False,
    }

    # 1. Start Ollama
    status["ollama_running"] = start_ollama()
    if not status["ollama_running"]:
        return status

    status["installed_models"] = get_installed_models()

    # 2. Find/get best model
    best = get_best_model_for_system()

    if best is None:
        status["recommendations"] = [
            f"Sin espacio suficiente (libre: {disk_free:.1f}GB, RAM: {ram_free:.1f}GB)",
            "Liberar espacio o usar API cloud (Groq/Gemini gratis)",
        ]
        return status

    if best.get("already_installed"):
        status["active_model"] = best["name"]
        # Update .env if different
        if os.getenv("OLLAMA_MODEL", "") != best["name"]:
            _update_env("OLLAMA_MODEL", best["name"])
        return status

    # 3. Download if space allows
    if auto_download:
        print(f"\n  💾 Espacio disponible: {disk_free:.1f}GB disco · {ram_free:.1f}GB RAM")
        print(f"  ✅ Modelo recomendado: {best['name']} ({best['size_gb']}GB) — {best['description']}")

        ok = download_model(best["name"])
        if ok:
            status["active_model"] = best["name"]
            status["downloaded"] = True
            _update_env("OLLAMA_MODEL", best["name"])
            print(f"  ✅ {best['name']} listo para uso")
        else:
            status["recommendations"] = [
                f"No se pudo descargar {best['name']}",
                "Ejecutar manualmente: ollama pull " + best["name"],
            ]
    else:
        status["recommendations"] = [
            f"Modelo disponible para descargar: {best['name']} ({best['size_gb']}GB)",
            "Ejecutar: python ollama_manager.py --download",
        ]

    return status


def _update_env(key: str, value: str):
    env_path = Path(__file__).parent / ".env"
    if env_path.exists():
        content = env_path.read_text()
        if f"{key}=" in content:
            import re
            content = re.sub(rf"^{key}=.*$", f"{key}={value}", content, flags=re.MULTILINE)
        else:
            content += f"\n{key}={value}\n"
        env_path.write_text(content)
        os.environ[key] = value


def list_recommendations() -> str:
    disk_free = _get_disk_free_gb()
    ram_free = _get_ram_free_gb()
    installed = get_installed_models()

    lines = [
        f"\n🤖 Modelos Ollama recomendados para tu sistema",
        f"   Disco libre: {disk_free:.1f}GB | RAM libre: {ram_free:.1f}GB\n",
    ]

    for m in RECOMMENDED_MODELS:
        fits = disk_free >= m["size_gb"] + DISK_BUFFER_GB and ram_free >= m["ram_gb"] + RAM_BUFFER_GB
        is_installed = any(m["name"].split(":")[0] in inst for inst in installed)
        status = "✅ Instalado" if is_installed else ("⬇️ Cabe" if fits else "❌ No cabe")
        lines.append(
            f"  {status:<14} {m['name']:<50} {m['size_gb']}GB — {m['description']}"
        )

    return "\n".join(lines)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Ollama Manager")
    parser.add_argument("--status", action="store_true", help="Ver estado y modelos")
    parser.add_argument("--download", action="store_true", help="Descargar mejor modelo disponible")
    parser.add_argument("--list", action="store_true", help="Ver modelos recomendados")
    parser.add_argument("--model", type=str, help="Descargar modelo específico")
    args = parser.parse_args()

    if args.list:
        print(list_recommendations())
    elif args.model:
        start_ollama()
        download_model(args.model)
    elif args.download:
        ensure_model(auto_download=True)
    else:
        # Default: status
        running = is_running()
        if running:
            models = get_installed_models()
            print(f"✅ Ollama corriendo | Modelos: {len(models)}")
            for m in models:
                print(f"  - {m}")
        else:
            print("❌ Ollama no disponible")
        print(list_recommendations())
