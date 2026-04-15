"""
ide_detector.py — Detector de IDE activo (VSCode / Windsurf / Cursor / Zed)
Pausa el agente automáticamente cuando el IDE está bajo carga alta
Notificación de suma importancia · Control total terminal + dashboard
"""
import os
import re
import time
import signal
import logging
import threading
import subprocess
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

# Shared pause flag — agent_runner checks this between phases
PAUSE_FLAG_FILE = Path(__file__).parent / "states" / ".agent_paused"

# Detection config
IDE_PROCESS_PATTERNS = [
    "code",           # VSCode
    "windsurf",       # Windsurf
    "cursor",         # Cursor IDE
    "zed",            # Zed editor
    "nvim",           # Neovim (heavy session)
    "idea",           # IntelliJ IDEA
    "pycharm",        # PyCharm
    "sublime_text",   # Sublime Text
]

# Thresholds that trigger auto-pause
CPU_THRESHOLD_PCT   = 65    # CPU above this % → check if IDE is competing
RAM_MIN_FREE_GB     = 2.0   # RAM below this → definitely pause
RAM_WARN_FREE_GB    = 3.0   # RAM below this → warn


@dataclass
class SystemSnapshot:
    cpu_pct: float = 0.0
    ram_total_gb: float = 0.0
    ram_free_gb: float = 0.0
    ram_used_pct: float = 0.0
    ide_processes: list = field(default_factory=list)
    ide_cpu_pct: float = 0.0
    timestamp: float = field(default_factory=time.time)

    @property
    def should_pause(self) -> bool:
        return (
            self.ram_free_gb < RAM_MIN_FREE_GB or
            (bool(self.ide_processes) and self.cpu_pct > CPU_THRESHOLD_PCT)
        )

    @property
    def should_warn(self) -> bool:
        return self.ram_free_gb < RAM_WARN_FREE_GB and not self.should_pause


def _read_proc_file(path: str) -> str:
    try:
        with open(path, "r") as f:
            return f.read()
    except (PermissionError, FileNotFoundError, ProcessLookupError):
        return ""


def get_system_snapshot() -> SystemSnapshot:
    snap = SystemSnapshot()

    # ── RAM (from /proc/meminfo) ─────────────────────────────
    meminfo = _read_proc_file("/proc/meminfo")
    mem = {}
    for line in meminfo.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            mem[parts[0].rstrip(":")] = int(parts[1])
    total_kb = mem.get("MemTotal", 0)
    avail_kb = mem.get("MemAvailable", 0)
    snap.ram_total_gb = total_kb / (1024 ** 2)
    snap.ram_free_gb  = avail_kb / (1024 ** 2)
    snap.ram_used_pct = ((total_kb - avail_kb) / max(total_kb, 1)) * 100

    # ── CPU (from /proc/stat, two samples) ──────────────────
    def _cpu_times():
        line = _read_proc_file("/proc/stat").splitlines()[0]
        vals = list(map(int, line.split()[1:]))
        idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
        total = sum(vals)
        return idle, total

    idle1, total1 = _cpu_times()
    time.sleep(0.15)
    idle2, total2 = _cpu_times()
    diff_idle  = idle2  - idle1
    diff_total = total2 - total1
    snap.cpu_pct = 100.0 * (1.0 - diff_idle / max(diff_total, 1))

    # ── IDE processes (from /proc/[pid]/cmdline) ─────────────
    ide_found = []
    try:
        for pid_dir in Path("/proc").iterdir():
            if not pid_dir.name.isdigit():
                continue
            cmdline = _read_proc_file(str(pid_dir / "cmdline"))
            cmdline_clean = cmdline.replace("\x00", " ").lower()
            for pattern in IDE_PROCESS_PATTERNS:
                if pattern in cmdline_clean:
                    # Get a nice name
                    parts = cmdline_clean.split()
                    name = parts[0].split("/")[-1] if parts else pattern
                    pid = pid_dir.name
                    if {"name": name, "pid": pid} not in ide_found:
                        ide_found.append({"name": name, "pid": pid})
                    break
    except Exception as e:
        logger.debug(f"Process scan error: {e}")

    snap.ide_processes = ide_found
    return snap


# ── Pause / Resume ──────────────────────────────────────────────────────────

def is_paused() -> bool:
    return PAUSE_FLAG_FILE.exists()


def pause_agent(reason: str = "IDE detectado", notify: bool = True):
    """Set the pause flag. agent_runner checks this between phases."""
    PAUSE_FLAG_FILE.parent.mkdir(exist_ok=True)
    PAUSE_FLAG_FILE.write_text(
        f"paused_at={int(time.time())}\nreason={reason}\n"
    )
    msg = f"⏸️  AGENTE PAUSADO: {reason}"
    logger.warning(msg)
    print(f"\n  {'!'*50}")
    print(f"  ⚠️  {msg}")
    print(f"  {'!'*50}\n")

    if notify:
        _send_notification(
            "⚠️ AGENTE PAUSADO — SUMA IMPORTANCIA",
            f"{reason}\nUsa: python ide_detector.py --resume\nO Dashboard → Control → Reanudar",
            urgency="critical"
        )


def resume_agent(notify: bool = True):
    """Remove the pause flag, allowing the agent to continue."""
    if PAUSE_FLAG_FILE.exists():
        PAUSE_FLAG_FILE.unlink()
    msg = "▶️  AGENTE REANUDADO"
    logger.info(msg)
    print(f"\n  ✅ {msg}\n")
    if notify:
        _send_notification("✅ Agente Reanudado", "El agente puede continuar.", urgency="normal")


def wait_if_paused(check_interval: float = 5.0):
    """Called by agent_runner between phases. Blocks until resumed."""
    if not PAUSE_FLAG_FILE.exists():
        return

    print(f"\n  ⏸️  Agente pausado — esperando reanudación...")
    print(f"  Reanudar: python ide_detector.py --resume")
    print(f"  O Dashboard → sección Control\n")

    while PAUSE_FLAG_FILE.exists():
        time.sleep(check_interval)

    print(f"  ▶️  Reanudando agente...\n")


def _send_notification(title: str, message: str, urgency: str = "normal"):
    try:
        subprocess.run(
            ["notify-send", "-u", urgency, "-t", "10000", title, message],
            capture_output=True, timeout=5
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        pass  # Desktop notifications not available — already printed to console


# ── Background Monitor ───────────────────────────────────────────────────────

class IDEMonitor:
    """Runs in background thread, checks system resources every N seconds."""

    def __init__(self, check_interval: int = 30, auto_pause: bool = True):
        self.interval = check_interval
        self.auto_pause = auto_pause
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._last_snapshot: Optional[SystemSnapshot] = None
        self._consecutive_high = 0   # consecutive high-load readings
        self.CONSECUTIVE_BEFORE_PAUSE = 2  # wait 2 readings before pausing

    def start(self):
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()
        logger.info(f"🖥️  IDE Monitor iniciado (intervalo {self.interval}s)")

    def stop(self):
        self._running = False

    def get_snapshot(self) -> Optional[SystemSnapshot]:
        return self._last_snapshot

    def _loop(self):
        while self._running:
            try:
                snap = get_system_snapshot()
                self._last_snapshot = snap

                if snap.should_pause and self.auto_pause and not is_paused():
                    self._consecutive_high += 1
                    if self._consecutive_high >= self.CONSECUTIVE_BEFORE_PAUSE:
                        ide_names = ", ".join(p["name"] for p in snap.ide_processes) or "Uso alto de recursos"
                        reason = (
                            f"RAM libre: {snap.ram_free_gb:.1f}GB — IDE activo: {ide_names}"
                            if snap.ide_processes else
                            f"RAM libre crítica: {snap.ram_free_gb:.1f}GB"
                        )
                        pause_agent(reason=reason, notify=True)
                        self._consecutive_high = 0
                elif snap.should_warn and not is_paused():
                    logger.warning(
                        f"⚠️ RAM baja: {snap.ram_free_gb:.1f}GB libre — "
                        f"IDEs activos: {[p['name'] for p in snap.ide_processes]}"
                    )
                else:
                    if is_paused():
                        # Auto-resume if resources are OK again
                        if snap.ram_free_gb >= RAM_WARN_FREE_GB and not snap.ide_processes:
                            pause_info = PAUSE_FLAG_FILE.read_text() if PAUSE_FLAG_FILE.exists() else ""
                            if "auto" in pause_info.lower():
                                resume_agent(notify=True)
                    self._consecutive_high = 0

            except Exception as e:
                logger.debug(f"Monitor iteration error: {e}")

            time.sleep(self.interval)

    def status_dict(self) -> dict:
        snap = self._last_snapshot
        if not snap:
            return {"running": self._running, "snapshot": None, "paused": is_paused()}
        return {
            "running": self._running,
            "paused": is_paused(),
            "cpu_pct": round(snap.cpu_pct, 1),
            "ram_free_gb": round(snap.ram_free_gb, 1),
            "ram_used_pct": round(snap.ram_used_pct, 1),
            "ide_processes": snap.ide_processes,
            "should_pause": snap.should_pause,
            "should_warn": snap.should_warn,
            "last_check": int(snap.timestamp),
        }


# ── Singleton for use in agent_runner ────────────────────────────────────────

_monitor_instance: Optional[IDEMonitor] = None


def get_monitor() -> IDEMonitor:
    global _monitor_instance
    if _monitor_instance is None:
        _monitor_instance = IDEMonitor(check_interval=30, auto_pause=True)
    return _monitor_instance


def start_background_monitor():
    """Start IDE monitor as daemon. Called once at agent startup."""
    monitor = get_monitor()
    if not monitor._running:
        monitor.start()


# ── CLI ──────────────────────────────────────────────────────────────────────

def main():
    import argparse
    parser = argparse.ArgumentParser(description="IDE Detector — Control del agente")
    parser.add_argument("--status",  action="store_true", help="Ver estado actual")
    parser.add_argument("--pause",   action="store_true", help="Pausar agente manualmente")
    parser.add_argument("--resume",  action="store_true", help="Reanudar agente")
    parser.add_argument("--monitor", action="store_true", help="Monitor continuo en terminal")
    parser.add_argument("--reason",  type=str, default="Pausado manualmente por el usuario")
    args = parser.parse_args()

    if args.pause:
        pause_agent(reason=args.reason)
    elif args.resume:
        resume_agent()
    elif args.monitor:
        print("🖥️  Monitor activo — Ctrl+C para detener")
        print(f"   Auto-pausa: RAM < {RAM_MIN_FREE_GB}GB ó CPU > {CPU_THRESHOLD_PCT}% con IDE activo\n")
        try:
            while True:
                snap = get_system_snapshot()
                ide_str = ", ".join(p["name"] for p in snap.ide_processes) or "ninguno"
                status = "⏸️ PAUSADO" if is_paused() else ("🔴 ALTO" if snap.should_pause else ("⚠️ AVISO" if snap.should_warn else "✅ OK"))
                print(
                    f"\r  {status} | CPU: {snap.cpu_pct:5.1f}% | "
                    f"RAM libre: {snap.ram_free_gb:.1f}GB ({100-snap.ram_used_pct:.0f}%) | "
                    f"IDE: {ide_str:<20}",
                    end="", flush=True
                )
                time.sleep(3)
        except KeyboardInterrupt:
            print("\n")
    else:
        # Default: show status
        snap = get_system_snapshot()
        paused = is_paused()
        print(f"\n🖥️  Estado del sistema")
        print(f"  CPU: {snap.cpu_pct:.1f}%")
        print(f"  RAM: {snap.ram_free_gb:.1f}GB libre / {snap.ram_total_gb:.1f}GB total ({snap.ram_used_pct:.0f}% usado)")
        print(f"  IDEs activos: {[p['name'] for p in snap.ide_processes] or 'ninguno'}")
        print(f"  Agente: {'⏸️ PAUSADO' if paused else '▶️ ACTIVO'}")
        if snap.should_pause:
            print(f"  ⚠️  Recursos altos — recomendado pausar el agente")
        elif snap.should_warn:
            print(f"  ⚠️  RAM baja — monitorear")

        print(f"\n  Comandos:")
        print(f"    python ide_detector.py --pause    # Pausar agente")
        print(f"    python ide_detector.py --resume   # Reanudar agente")
        print(f"    python ide_detector.py --monitor  # Monitor continuo")


if __name__ == "__main__":
    main()
