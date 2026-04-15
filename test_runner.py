"""
test_runner.py — Tests de ejecución REAL del proyecto generado
docker-compose up → HTTP health checks → pytest → analiza logs de error
No es análisis estático — ejecuta el código y mide resultados
"""
import os
import re
import json
import time
import logging
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class TestResult:
    name: str
    passed: bool
    output: str = ""
    error: str = ""
    duration_s: float = 0.0


@dataclass
class RunnerReport:
    project_dir: str
    docker_available: bool = False
    docker_up: bool = False
    health_checks: list = field(default_factory=list)
    pytest_results: list = field(default_factory=list)
    errors_found: list = field(default_factory=list)
    warnings_found: list = field(default_factory=list)
    total_tests: int = 0
    passed_tests: int = 0
    failed_tests: int = 0
    overall_pass: bool = False

    def to_dict(self) -> dict:
        return self.__dict__.copy()


class TestRunner:
    HEALTH_ENDPOINTS = [
        "/health", "/api/health", "/", "/api",
        "/docs",    # FastAPI auto-docs
        "/status",
    ]

    def __init__(self, project_dir: Path):
        self.project_dir = Path(project_dir)
        self._container_name = f"agent_test_{project_dir.name}"

    def _run(self, cmd: list, cwd: Path = None,
             timeout: int = 120) -> subprocess.CompletedProcess:
        return subprocess.run(
            cmd, cwd=str(cwd or self.project_dir),
            capture_output=True, text=True, timeout=timeout
        )

    def _docker_available(self) -> bool:
        try:
            r = self._run(["docker", "info"], timeout=10)
            return r.returncode == 0
        except Exception:
            return False

    def _docker_compose_up(self) -> TestResult:
        """Start docker-compose services."""
        start = time.monotonic()
        compose_file = (self.project_dir / "docker-compose.yml")
        if not compose_file.exists():
            return TestResult("docker_compose_up", False,
                             error="No docker-compose.yml found")

        logger.info("🐳 docker-compose up -d...")
        print("  🐳 Iniciando docker-compose...")
        r = self._run(
            ["docker", "compose", "up", "-d", "--build", "--remove-orphans"],
            timeout=300
        )
        duration = time.monotonic() - start

        if r.returncode != 0:
            # Parse common errors
            stderr = r.stderr
            if "port is already allocated" in stderr:
                error = "Puerto ocupado — otro servicio usando el mismo puerto"
            elif "pull access denied" in stderr:
                error = "Imagen Docker privada/no existe"
            elif "failed to solve" in stderr or "failed to build" in stderr:
                error = f"Build fallido: {stderr[-300:]}"
            else:
                error = stderr[-300:]
            return TestResult("docker_compose_up", False,
                             output=r.stdout[-200:], error=error,
                             duration_s=duration)

        # Wait for services to be ready
        time.sleep(8)
        return TestResult("docker_compose_up", True,
                         output="Services started", duration_s=duration)

    def _http_health_checks(self, ports: list = None) -> list[TestResult]:
        """Check HTTP health endpoints."""
        if not ports:
            ports = self._detect_ports()

        results = []
        for port in ports:
            for endpoint in self.HEALTH_ENDPOINTS:
                url = f"http://localhost:{port}{endpoint}"
                try:
                    req = urllib.request.Request(url)
                    with urllib.request.urlopen(req, timeout=5) as resp:
                        body = resp.read().decode("utf-8", errors="replace")[:200]
                        results.append(TestResult(
                            f"HTTP GET {url}",
                            True,
                            output=f"Status {resp.status}: {body[:100]}"
                        ))
                        logger.info(f"✅ {url} → {resp.status}")
                        break  # One success per port is enough
                except urllib.error.HTTPError as e:
                    if e.code < 500:  # 4xx = server is up, just unauthorized
                        results.append(TestResult(
                            f"HTTP GET {url}", True,
                            output=f"Status {e.code} (server responding)"))
                        break
                except Exception:
                    continue  # Try next endpoint

        if not results:
            results.append(TestResult(
                "HTTP health checks", False,
                error="No HTTP endpoints responded. Services may not be running."
            ))
        return results

    def _detect_ports(self) -> list:
        """Detect ports from docker-compose.yml."""
        compose = self.project_dir / "docker-compose.yml"
        if not compose.exists():
            return [8000, 3000, 8080]
        content = compose.read_text()
        ports = re.findall(r'[-\s]"?(\d{4,5}):\d+', content)
        return [int(p) for p in ports[:3]] if ports else [8000, 3000]

    def _run_pytest(self) -> list[TestResult]:
        """Find and run pytest tests."""
        test_dirs = list(self.project_dir.glob("tests/")) + \
                    list(self.project_dir.glob("backend/tests/")) + \
                    list(self.project_dir.glob("test/"))

        if not test_dirs:
            # Check for any test files
            test_files = list(self.project_dir.rglob("test_*.py"))
            if not test_files:
                return [TestResult("pytest", False,
                                  error="No test files found in project")]

        results = []
        for test_dir in (test_dirs or [self.project_dir]):
            if not test_dir.exists():
                continue
            r = self._run(
                ["python3", "-m", "pytest", str(test_dir),
                 "-v", "--tb=short", "--no-header", "-q"],
                cwd=self.project_dir, timeout=120
            )
            output = r.stdout + r.stderr
            passed = r.returncode == 0

            # Parse pytest summary
            summary_match = re.search(r'(\d+) passed', output)
            failed_match = re.search(r'(\d+) failed', output)
            n_passed = int(summary_match.group(1)) if summary_match else 0
            n_failed = int(failed_match.group(1)) if failed_match else 0

            results.append(TestResult(
                f"pytest {test_dir.name}",
                passed,
                output=f"{n_passed} passed, {n_failed} failed\n{output[-500:]}",
                error="" if passed else output[-300:]
            ))

        return results

    def _collect_docker_logs(self) -> str:
        """Get logs from all running containers."""
        try:
            r = self._run(
                ["docker", "compose", "logs", "--tail=100"],
                timeout=30
            )
            return r.stdout + r.stderr
        except Exception:
            return ""

    def _parse_errors_from_logs(self, logs: str) -> list:
        """Extract error patterns from Docker/app logs."""
        error_patterns = [
            (r'Error: .{10,150}', "app_error"),
            (r'ERROR: .{10,150}', "app_error"),
            (r'Traceback \(most recent call last\)', "python_exception"),
            (r'ImportError: .{10,100}', "import_error"),
            (r'ModuleNotFoundError: .{10,100}', "module_missing"),
            (r'sqlalchemy\.exc\.\w+: .{10,150}', "db_error"),
            (r'connection refused', "connection_refused"),
            (r'OperationalError: .{10,150}', "db_connection"),
            (r'SyntaxError: .{10,100}', "syntax_error"),
        ]
        errors = []
        for pattern, category in error_patterns:
            matches = re.findall(pattern, logs, re.IGNORECASE)
            for m in matches[:3]:  # Max 3 per pattern
                errors.append({
                    "category": category,
                    "message": m.strip()[:200],
                    "source": "docker_logs"
                })
        return errors

    def _docker_compose_down(self):
        """Stop and remove containers."""
        try:
            self._run(["docker", "compose", "down", "--remove-orphans"], timeout=60)
            logger.info("🐳 docker-compose down complete")
        except Exception:
            pass

    def run(self, keep_running: bool = False) -> RunnerReport:
        """Run full test suite. Returns RunnerReport."""
        report = RunnerReport(project_dir=str(self.project_dir))
        report.docker_available = self._docker_available()

        print(f"\n  🧪 Test Runner — {self.project_dir.name}")

        # Step 1: pytest (always, doesn't need Docker)
        print("  ▶ Ejecutando pytest...")
        pytest_results = self._run_pytest()
        report.pytest_results = [r.__dict__ for r in pytest_results]
        for r in pytest_results:
            print(f"  {'✅' if r.passed else '❌'} {r.name}")
            if not r.passed and r.error:
                report.errors_found.append({
                    "category": "pytest_failure",
                    "message": r.error[:200],
                    "source": "pytest"
                })

        # Step 2: Docker tests (if available and compose file exists)
        if report.docker_available:
            compose_up = self._docker_compose_up()
            report.docker_up = compose_up.passed
            print(f"  {'✅' if compose_up.passed else '❌'} docker-compose up")

            if compose_up.passed:
                # HTTP health checks
                print("  ▶ Health checks HTTP...")
                http_results = self._http_health_checks()
                report.health_checks = [r.__dict__ for r in http_results]
                for r in http_results:
                    print(f"  {'✅' if r.passed else '❌'} {r.name}")

                # Collect logs
                logs = self._collect_docker_logs()
                log_errors = self._parse_errors_from_logs(logs)
                report.errors_found.extend(log_errors)

                if log_errors:
                    print(f"  ⚠️  {len(log_errors)} errores en logs de Docker")
                    # Save raw logs for error solver
                    log_file = self.project_dir / "test_logs.txt"
                    log_file.write_text(logs)

                if not keep_running:
                    self._docker_compose_down()
            else:
                report.errors_found.append({
                    "category": "docker_up_failed",
                    "message": compose_up.error,
                    "source": "docker_compose"
                })
        else:
            print("  ℹ️  Docker no disponible — solo tests estáticos")

        # Calculate summary
        all_results = pytest_results
        report.total_tests = len(all_results)
        report.passed_tests = sum(1 for r in all_results if r.passed)
        report.failed_tests = report.total_tests - report.passed_tests
        report.overall_pass = (
            report.failed_tests == 0 and
            len(report.errors_found) == 0
        )

        # Save report
        report_path = self.project_dir / "test_report.json"
        report_path.write_text(json.dumps(report.to_dict(), indent=2))

        status = "✅ TODOS PASARON" if report.overall_pass else f"❌ {report.failed_tests} fallaron"
        print(f"\n  📊 Tests: {report.passed_tests}/{report.total_tests} — {status}")

        return report
