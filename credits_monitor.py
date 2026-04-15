"""
credits_monitor.py — Monitor de créditos con alertas desktop Ubuntu
Corre en background · Alertas cuando hay cooldown o RAM baja
"""
import os
import sys
import time
import json
import logging
import argparse
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')


def notify(title: str, message: str, urgency: str = "normal"):
    """Send desktop notification via notify-send."""
    try:
        subprocess.run(
            ["notify-send", "-u", urgency, title, message],
            check=False, capture_output=True, timeout=5
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        print(f"[ALERT] {title}: {message}")


def get_ram_usage() -> dict:
    """Returns RAM info without psutil."""
    try:
        with open('/proc/meminfo') as f:
            info = {}
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    info[parts[0].rstrip(':')] = int(parts[1])
            total_mb = info.get('MemTotal', 0) // 1024
            avail_mb = info.get('MemAvailable', 0) // 1024
            used_mb = total_mb - avail_mb
            pct = (used_mb / total_mb * 100) if total_mb > 0 else 0
            return {"total_mb": total_mb, "used_mb": used_mb,
                    "available_mb": avail_mb, "percent": pct}
    except Exception:
        return {"total_mb": 0, "used_mb": 0, "available_mb": 16000, "percent": 0}


def get_cpu_temp() -> float:
    """Returns CPU temperature from thermal zone."""
    try:
        for zone in Path('/sys/class/thermal').glob('thermal_zone*'):
            temp_file = zone / 'temp'
            if temp_file.exists():
                return int(temp_file.read_text()) / 1000
    except Exception:
        pass
    return 0.0


def get_api_status() -> dict:
    """Check platform manager status."""
    try:
        sys.path.insert(0, str(Path(__file__).parent))
        from platform_manager import PlatformManager
        pm = PlatformManager()
        return pm.status()
    except Exception as e:
        return {"error": str(e)}


class Monitor:
    def __init__(self, interval: int = 60):
        self.interval = interval
        self._alerts_sent = set()

    def check(self):
        """Run one check cycle."""
        # RAM check
        ram = get_ram_usage()
        avail_gb = ram["available_mb"] / 1024
        if avail_gb < 1.5:
            key = f"ram_low_{int(time.time() // 3600)}"
            if key not in self._alerts_sent:
                notify("⚠️ RAM baja", f"Solo {avail_gb:.1f}GB disponibles", "critical")
                self._alerts_sent.add(key)
                logger.warning(f"RAM baja: {avail_gb:.1f}GB disponibles")

        # CPU temp check
        temp = get_cpu_temp()
        if temp > 82:
            key = f"temp_high_{int(time.time() // 1800)}"
            if key not in self._alerts_sent:
                notify("🌡️ CPU caliente", f"Temperatura: {temp:.0f}°C", "critical")
                self._alerts_sent.add(key)
                logger.warning(f"CPU temp alta: {temp:.0f}°C")

        # API cooldown check
        api_status = get_api_status()
        if isinstance(api_status, dict) and "error" not in api_status:
            for provider, info in api_status.items():
                if isinstance(info, dict) and info.get("in_cooldown"):
                    key = f"cooldown_{provider}_{int(time.time() // 300)}"
                    if key not in self._alerts_sent:
                        notify(f"⏱️ {provider} cooldown",
                               "Cambiando al siguiente proveedor", "normal")
                        self._alerts_sent.add(key)

    def status(self):
        """Print current status."""
        ram = get_ram_usage()
        temp = get_cpu_temp()
        api = get_api_status()

        print(f"\n{'='*50}")
        print(f"📊 Estado del sistema — {time.strftime('%H:%M:%S')}")
        print(f"{'='*50}")
        print(f"  💾 RAM: {ram['used_mb']/1024:.1f}GB / {ram['total_mb']/1024:.1f}GB "
              f"({ram['percent']:.0f}%) — {ram['available_mb']/1024:.1f}GB libre")
        print(f"  🌡️  CPU: {temp:.0f}°C")

        if isinstance(api, dict) and "error" not in api:
            print(f"\n  🤖 Proveedores:")
            for provider, info in api.items():
                if isinstance(info, dict):
                    status = "✅ OK" if info.get("accounts", 0) > 0 and not info.get("in_cooldown") else \
                             "⏱️ Cooldown" if info.get("in_cooldown") else "❌ Sin key"
                    print(f"    {provider}: {status} ({info.get('accounts', 0)} cuentas, "
                          f"{info.get('tokens_used', 0):,} tokens)")

    def run(self):
        """Run monitor loop indefinitely."""
        print(f"🔍 Monitor iniciado (intervalo: {self.interval}s) — Ctrl+C para detener")
        while True:
            try:
                self.check()
                time.sleep(self.interval)
            except KeyboardInterrupt:
                print("\n⏹️  Monitor detenido")
                break
            except Exception as e:
                logger.error(f"Monitor error: {e}")
                time.sleep(self.interval)

    def install_service(self):
        """Install as systemd user service."""
        service_content = f"""[Unit]
Description=Agente Autónomo IA — Monitor de créditos
After=network.target

[Service]
Type=simple
ExecStart={sys.executable} {Path(__file__).absolute()} --loop
Restart=on-failure
RestartSec=30

[Install]
WantedBy=default.target
"""
        service_dir = Path.home() / ".config" / "systemd" / "user"
        service_dir.mkdir(parents=True, exist_ok=True)
        service_file = service_dir / "mk-credits-monitor.service"
        service_file.write_text(service_content)

        subprocess.run(["systemctl", "--user", "daemon-reload"])
        subprocess.run(["systemctl", "--user", "enable", "mk-credits-monitor"])
        subprocess.run(["systemctl", "--user", "start", "mk-credits-monitor"])
        print(f"✅ Servicio instalado: {service_file}")


def main():
    parser = argparse.ArgumentParser(description="Monitor de créditos")
    parser.add_argument("--loop", action="store_true", help="Correr en loop continuo")
    parser.add_argument("--status", action="store_true", help="Ver estado actual")
    parser.add_argument("--install-service", action="store_true")
    parser.add_argument("--interval", type=int, default=60, help="Intervalo en segundos")
    args = parser.parse_args()

    monitor = Monitor(interval=args.interval)

    if args.install_service:
        monitor.install_service()
    elif args.status:
        monitor.status()
    elif args.loop:
        monitor.run()
    else:
        monitor.status()


if __name__ == "__main__":
    main()
