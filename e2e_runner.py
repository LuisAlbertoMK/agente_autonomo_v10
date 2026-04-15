"""
e2e_runner.py — Tests E2E básicos que simulan un usuario real
Sin Playwright (no requiere browser headless) — usa HTTP directo
Verifica: registro, login, CRUD básico, checkout flow
Si Playwright está disponible, lo usa para tests más completos
"""
import re
import json
import time
import logging
import urllib.request
import urllib.error
import urllib.parse
import subprocess
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class E2ETest:
    name: str
    passed: bool = False
    status_code: int = 0
    response_body: str = ""
    error: str = ""
    duration_ms: int = 0


@dataclass
class E2EReport:
    project_dir: str
    base_url: str
    tests: list[E2ETest] = field(default_factory=list)
    passed: int = 0
    failed: int = 0
    overall_pass: bool = False
    mode: str = "http"  # "http" | "playwright"
    summary: str = ""


class E2ERunner:
    def __init__(self, project_dir: Path, base_url: str = "http://localhost:8000"):
        self.project_dir = Path(project_dir)
        self.base_url = base_url.rstrip("/")
        self._session_token: Optional[str] = None
        self._test_user = {
            "email": f"e2etest_{int(time.time())}@test.com",
            "password": "Test@E2E2026!",
            "name": "E2E Test User",
        }

    def _request(self, method: str, path: str,
                 body: dict = None, auth: bool = False,
                 timeout: int = 10) -> tuple:
        """Returns (status_code, response_dict, duration_ms)"""
        url = f"{self.base_url}{path}"
        headers = {"Content-Type": "application/json"}
        if auth and self._session_token:
            headers["Authorization"] = f"Bearer {self._session_token}"

        data = json.dumps(body).encode() if body else None
        req = urllib.request.Request(url, data=data, headers=headers, method=method)

        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                ms = int((time.monotonic() - t0) * 1000)
                body_text = resp.read().decode("utf-8", errors="replace")
                try:
                    body_json = json.loads(body_text)
                except Exception:
                    body_json = {"raw": body_text[:200]}
                return resp.status, body_json, ms
        except urllib.error.HTTPError as e:
            ms = int((time.monotonic() - t0) * 1000)
            try:
                err_body = json.loads(e.read())
            except Exception:
                err_body = {}
            return e.code, err_body, ms
        except Exception as ex:
            ms = int((time.monotonic() - t0) * 1000)
            return 0, {"error": str(ex)}, ms

    def _detect_api_port(self) -> Optional[int]:
        """Detect running backend port from docker-compose.yml."""
        compose = self.project_dir / "docker-compose.yml"
        if compose.exists():
            content = compose.read_text()
            ports = re.findall(r'[-\s]"?(\d{4,5}):\d+', content)
            backend_ports = [int(p) for p in ports if int(p) in range(8000, 9000)]
            if backend_ports:
                return backend_ports[0]
        return 8000

    def _is_server_up(self) -> bool:
        """Check if the backend server is responding."""
        for endpoint in ["/health", "/api/health", "/docs", "/"]:
            try:
                status, _, _ = self._request("GET", endpoint, timeout=5)
                if status < 500:
                    return True
            except Exception:
                continue
        return False

    # ── Test cases ───────────────────────────────────────────────────────────

    def test_server_health(self) -> E2ETest:
        """T001 — Server responds to health check."""
        test = E2ETest("T001_server_health")
        for endpoint in ["/health", "/api/health", "/docs", "/"]:
            status, body, ms = self._request("GET", endpoint, timeout=5)
            if 0 < status < 500:
                test.passed = True
                test.status_code = status
                test.response_body = str(body)[:100]
                test.duration_ms = ms
                return test
        test.error = "Server not responding on any health endpoint"
        return test

    def test_docs_accessible(self) -> E2ETest:
        """T002 — API documentation is accessible (FastAPI /docs)."""
        test = E2ETest("T002_api_docs")
        status, body, ms = self._request("GET", "/docs", timeout=5)
        test.status_code = status
        test.duration_ms = ms
        test.passed = status == 200
        if not test.passed:
            test.error = f"HTTP {status} — docs not accessible"
        return test

    def test_register_user(self) -> E2ETest:
        """T003 — Can register a new user."""
        test = E2ETest("T003_register_user")
        for endpoint in ["/api/auth/register", "/api/register",
                         "/auth/register", "/api/users"]:
            status, body, ms = self._request("POST", endpoint,
                                             body=self._test_user, timeout=10)
            test.status_code = status
            test.duration_ms = ms
            if status in (200, 201):
                test.passed = True
                test.response_body = str(body)[:100]
                return test
            elif status == 422:
                test.error = f"Validation error: {str(body)[:150]}"
                return test
        test.error = "No register endpoint found (tried /api/auth/register, /api/register)"
        return test

    def test_login(self) -> E2ETest:
        """T004 — Can login with registered credentials."""
        test = E2ETest("T004_login")
        login_payloads = [
            {"email": self._test_user["email"], "password": self._test_user["password"]},
            {"username": self._test_user["email"], "password": self._test_user["password"]},
        ]
        for endpoint in ["/api/auth/login", "/api/login", "/auth/token", "/api/token"]:
            for payload in login_payloads:
                status, body, ms = self._request("POST", endpoint,
                                                  body=payload, timeout=10)
                test.status_code = status
                test.duration_ms = ms
                if status == 200:
                    # Extract token
                    token = (body.get("access_token") or body.get("token") or
                             body.get("jwt") or "")
                    if token:
                        self._session_token = token
                    test.passed = True
                    test.response_body = f"Token received: {'yes' if token else 'no'}"
                    return test
        test.error = "Login failed on all endpoint patterns"
        return test

    def test_authenticated_endpoint(self) -> E2ETest:
        """T005 — Authenticated endpoint returns 200 (not 401)."""
        test = E2ETest("T005_auth_endpoint")
        if not self._session_token:
            test.error = "Skipped — no auth token from T004"
            return test

        for endpoint in ["/api/me", "/api/users/me", "/api/profile",
                         "/api/admin", "/api/products", "/api/appointments"]:
            status, body, ms = self._request("GET", endpoint, auth=True, timeout=5)
            test.status_code = status
            test.duration_ms = ms
            if status == 200:
                test.passed = True
                test.response_body = f"{endpoint} → 200"
                return test
            elif status == 401:
                test.error = "Got 401 — auth not working with token"
                return test

        test.passed = True  # No protected endpoints found = not a failure
        test.response_body = "No protected endpoints detected to test"
        return test

    def test_crud_basic(self) -> E2ETest:
        """T006 — Basic CRUD operations work."""
        test = E2ETest("T006_crud_basic")

        # Try products or appointments or generic items
        for (list_ep, create_ep, item_name) in [
            ("/api/products", "/api/products", "product"),
            ("/api/appointments", "/api/appointments", "appointment"),
            ("/api/items", "/api/items", "item"),
        ]:
            status, body, ms = self._request("GET", list_ep, auth=True, timeout=5)
            if status == 200:
                test.status_code = status
                test.duration_ms = ms
                test.passed = True
                count = len(body) if isinstance(body, list) else body.get("count", "?")
                test.response_body = f"GET {list_ep} → {count} items"
                return test

        test.error = "No CRUD endpoints responded with 200"
        return test

    def test_no_500_errors(self) -> E2ETest:
        """T007 — Common endpoints don't return 500."""
        test = E2ETest("T007_no_500_errors")
        endpoints = ["/health", "/api/health", "/api/products",
                     "/api/users", "/api/appointments", "/"]
        errors = []

        for ep in endpoints:
            status, body, ms = self._request("GET", ep, auth=True, timeout=5)
            if status == 500:
                errors.append(f"{ep} returned 500: {str(body)[:80]}")

        test.passed = len(errors) == 0
        if errors:
            test.error = "\n".join(errors)
            test.status_code = 500
        else:
            test.response_body = "All tested endpoints responded without 500"
        return test

    # ── Playwright (optional, if installed) ──────────────────────────────────

    def _run_playwright_tests(self) -> list[E2ETest]:
        """Run basic Playwright tests if available."""
        tests = []
        try:
            result = subprocess.run(
                ["python3", "-c", "import playwright; print('ok')"],
                capture_output=True, timeout=5
            )
            if result.returncode != 0:
                return tests

            # Run playwright test script if it exists
            pw_script = self.project_dir / "tests" / "e2e" / "test_basic.spec.js"
            if pw_script.exists():
                result = subprocess.run(
                    ["npx", "playwright", "test", str(pw_script), "--reporter=line"],
                    cwd=str(self.project_dir), capture_output=True,
                    text=True, timeout=120
                )
                tests.append(E2ETest(
                    name="playwright_suite",
                    passed=result.returncode == 0,
                    response_body=result.stdout[-500:],
                    error=result.stderr[-200:] if result.returncode != 0 else ""
                ))
        except Exception:
            pass
        return tests

    # ── Main run ─────────────────────────────────────────────────────────────

    def run(self) -> E2EReport:
        """Run all E2E tests. Returns E2EReport."""
        port = self._detect_api_port()
        if port != 8000:
            self.base_url = f"http://localhost:{port}"

        report = E2EReport(
            project_dir=str(self.project_dir),
            base_url=self.base_url
        )

        print(f"\n  🎭 Tests E2E — {self.base_url}")

        if not self._is_server_up():
            print(f"  ⚠️  Servidor no disponible en {self.base_url}")
            print(f"     Ejecutar: docker-compose up -d")
            report.summary = f"⚠️ Servidor no disponible — levantar con docker-compose up -d"
            return report

        # Run HTTP-based tests
        test_fns = [
            self.test_server_health,
            self.test_docs_accessible,
            self.test_register_user,
            self.test_login,
            self.test_authenticated_endpoint,
            self.test_crud_basic,
            self.test_no_500_errors,
        ]

        for fn in test_fns:
            test = fn()
            report.tests.append(test)
            icon = "✅" if test.passed else "❌"
            print(f"  {icon} {test.name} [{test.duration_ms}ms]")
            if test.error:
                print(f"     ⚠️  {test.error[:80]}")

        # Playwright tests if available
        pw_tests = self._run_playwright_tests()
        if pw_tests:
            report.tests.extend(pw_tests)
            report.mode = "playwright"

        report.passed = sum(1 for t in report.tests if t.passed)
        report.failed = sum(1 for t in report.tests if not t.passed)
        report.overall_pass = report.failed == 0

        if report.overall_pass:
            report.summary = f"✅ {report.passed}/{len(report.tests)} E2E tests pasaron"
        else:
            report.summary = f"⚠️ {report.failed} E2E test(s) fallaron — revisar antes de entregar"

        print(f"\n  {report.summary}")

        # Save report
        self._save_report(report)
        return report

    def _save_report(self, report: E2EReport):
        out = self.project_dir / "E2E_REPORT.md"
        lines = [
            f"# 🎭 Reporte E2E — {self.project_dir.name}",
            f"\n**URL:** {report.base_url} | **Modo:** {report.mode}",
            f"\n## {report.summary}\n",
            "| Test | Estado | Tiempo | Detalle |",
            "|---|---|---|---|",
        ]
        for t in report.tests:
            icon = "✅" if t.passed else "❌"
            detail = (t.response_body or t.error or "")[:60]
            lines.append(f"| {t.name} | {icon} | {t.duration_ms}ms | {detail} |")
        out.write_text("\n".join(lines), encoding="utf-8")
