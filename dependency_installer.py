"""
dependency_installer.py — Instala dependencias automáticamente
pip (Python) · pnpm (Node.js, 87% menos disco) · apt (sistema)
Lee los archivos del proyecto generado y detecta qué instalar
"""
import os
import sys
import json
import logging
import subprocess
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


class DependencyInstaller:

    # System packages needed for common tools
    APT_PACKAGES = {
        "docker": ["docker.io", "docker-compose-v2"],
        "git": ["git"],
        "node": [],   # via nvm/NodeSource
        "pnpm": [],   # via npm install -g pnpm
    }

    def __init__(self, project_dir: Path):
        self.project_dir = Path(project_dir)
        self.results: list = []

    def _run(self, cmd: list, cwd: Path = None, timeout: int = 300) -> dict:
        """Run a shell command, return result dict."""
        try:
            result = subprocess.run(
                cmd, cwd=str(cwd or self.project_dir),
                capture_output=True, text=True, timeout=timeout
            )
            success = result.returncode == 0
            if not success:
                logger.warning(f"Command failed ({result.returncode}): {' '.join(cmd)}\n{result.stderr[:300]}")
            return {
                "cmd": " ".join(cmd),
                "success": success,
                "stdout": result.stdout[-500:],
                "stderr": result.stderr[-500:],
                "returncode": result.returncode,
            }
        except subprocess.TimeoutExpired:
            return {"cmd": " ".join(cmd), "success": False,
                    "error": "Timeout", "returncode": -1}
        except FileNotFoundError:
            return {"cmd": " ".join(cmd), "success": False,
                    "error": "Command not found", "returncode": -1}
        except Exception as e:
            return {"cmd": " ".join(cmd), "success": False,
                    "error": str(e), "returncode": -1}

    def _command_exists(self, cmd: str) -> bool:
        result = subprocess.run(["which", cmd], capture_output=True)
        return result.returncode == 0

    # ─── Python dependencies ──────────────────────────────────────────────────

    def install_python_deps(self, requirements_file: Path = None) -> dict:
        """Install Python dependencies from requirements.txt."""
        req = requirements_file or self.project_dir / "backend" / "requirements.txt"
        if not req.exists():
            req = self.project_dir / "requirements.txt"
        if not req.exists():
            return {"skipped": True, "reason": "No requirements.txt found"}

        logger.info(f"📦 Installing Python deps from {req}")
        print(f"  📦 pip install from {req.name}...")

        result = self._run(
            [sys.executable, "-m", "pip", "install", "-r", str(req),
             "--break-system-packages", "-q"],
            cwd=req.parent
        )
        self.results.append({"type": "pip", **result})
        return result

    # ─── Node.js / pnpm dependencies ─────────────────────────────────────────

    def ensure_pnpm(self) -> bool:
        """Ensure pnpm is installed. Install if missing."""
        if self._command_exists("pnpm"):
            logger.info("✅ pnpm already installed")
            return True

        logger.info("Installing pnpm...")
        print("  📦 Instalando pnpm (87% menos disco que npm)...")

        # Try via npm first
        if self._command_exists("npm"):
            result = self._run(["npm", "install", "-g", "pnpm"])
            if result["success"]:
                print("  ✅ pnpm instalado via npm")
                return True

        # Try via corepack (Node.js 16+)
        if self._command_exists("corepack"):
            result = self._run(["corepack", "enable"])
            result2 = self._run(["corepack", "prepare", "pnpm@latest", "--activate"])
            if result2["success"]:
                print("  ✅ pnpm instalado via corepack")
                return True

        # Try via official installer
        try:
            import urllib.request
            script = urllib.request.urlopen(
                "https://get.pnpm.io/install.sh", timeout=15
            ).read().decode()
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.sh',
                                             delete=False) as f:
                f.write(script)
                tmppath = f.name
            result = self._run(["bash", tmppath])
            if result["success"]:
                print("  ✅ pnpm instalado via get.pnpm.io")
                return True
        except Exception as e:
            logger.debug(f"pnpm installer failed: {e}")

        print("  ⚠️  pnpm no disponible — usando npm como fallback")
        return False

    def install_node_deps(self, frontend_dir: Path = None) -> dict:
        """Install Node.js deps using pnpm (fallback to npm)."""
        dirs_to_check = []
        if frontend_dir:
            dirs_to_check.append(frontend_dir)
        else:
            # Auto-detect directories with package.json
            for pkg in self.project_dir.rglob("package.json"):
                if "node_modules" not in str(pkg):
                    dirs_to_check.append(pkg.parent)

        if not dirs_to_check:
            return {"skipped": True, "reason": "No package.json found"}

        use_pnpm = self.ensure_pnpm()
        manager = "pnpm" if use_pnpm else "npm"
        results = []

        for dir_path in dirs_to_check:
            print(f"  📦 {manager} install in {dir_path.name}...")
            result = self._run([manager, "install"], cwd=dir_path, timeout=300)
            self.results.append({"type": f"node_{manager}", **result})
            results.append(result)
            if result["success"]:
                print(f"  ✅ {dir_path.name} deps installed")
            else:
                print(f"  ⚠️  {dir_path.name}: {result.get('stderr', '')[:100]}")

        all_ok = all(r["success"] for r in results)
        return {"success": all_ok, "results": results, "manager": manager}

    # ─── Docker check ─────────────────────────────────────────────────────────

    def check_docker(self) -> dict:
        """Check if Docker is available and compose file exists."""
        has_docker = self._command_exists("docker")
        has_compose = self._command_exists("docker-compose") or \
                      self._command_exists("docker") and \
                      subprocess.run(["docker", "compose", "version"],
                                    capture_output=True).returncode == 0
        compose_file = (self.project_dir / "docker-compose.yml").exists() or \
                       (self.project_dir / "docker-compose.yaml").exists()

        status = {
            "docker_installed": has_docker,
            "compose_available": has_compose,
            "compose_file_exists": compose_file,
            "ready": has_docker and has_compose and compose_file,
        }

        if not has_docker:
            status["install_hint"] = "sudo apt install docker.io docker-compose-v2"
        return status

    # ─── Main entry point ─────────────────────────────────────────────────────

    def install_all(self) -> dict:
        """Install all detected dependencies for the project."""
        print(f"\n  🔧 Instalando dependencias en: {self.project_dir.name}")

        report = {
            "python": None,
            "node": None,
            "docker": None,
            "pnpm_used": False,
        }

        # Python
        py_result = self.install_python_deps()
        report["python"] = py_result

        # Node
        node_result = self.install_node_deps()
        report["node"] = node_result
        report["pnpm_used"] = node_result.get("manager") == "pnpm"

        # Docker check
        docker_status = self.check_docker()
        report["docker"] = docker_status

        if not docker_status["ready"]:
            print(f"\n  ⚠️  Docker no disponible.")
            if not docker_status["docker_installed"]:
                print(f"     Instalar: {docker_status.get('install_hint', '')}")

        # Summary
        python_ok = py_result.get("success", py_result.get("skipped", False))
        node_ok = node_result.get("success", node_result.get("skipped", False))
        report["all_ok"] = python_ok and node_ok

        return report

    def report_summary(self, report: dict) -> str:
        lines = ["  📋 Resumen de instalación:"]
        python = report.get("python", {})
        node = report.get("node", {})
        docker = report.get("docker", {})

        py_icon = "✅" if python.get("success") or python.get("skipped") else "❌"
        node_icon = "✅" if node.get("success") or node.get("skipped") else "❌"
        pkg_mgr = "pnpm" if report.get("pnpm_used") else "npm"

        lines.append(f"  {py_icon} Python deps: {'OK' if python.get('success') else python.get('reason', 'Sin requirements.txt')}")
        lines.append(f"  {node_icon} Node deps ({pkg_mgr}): {'OK' if node.get('success') else node.get('reason', 'Error')}")
        docker_icon = "✅" if docker.get("ready") else "⚠️"
        lines.append(f"  {docker_icon} Docker: {'Listo' if docker.get('ready') else 'No disponible'}")
        if report.get("pnpm_used"):
            lines.append(f"  💾 pnpm activo — hasta 87% menos uso de disco vs npm")

        return "\n".join(lines)
