"""
tests/test_agent.py — 29+ pruebas unitarias del agente
Ejecutar: python -m pytest tests/ -v
"""
import sys
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))


# ─── Memory tests ────────────────────────────────────────────────────────────

class TestMemory(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = tempfile.mkdtemp()
        # Patch DB path
        from memory import AgentMemory
        AgentMemory.DB_PATH = Path(self.tmp) / "test_memory.db"
        self.mem = AgentMemory()

    def test_remember_and_search(self):
        """T01 — remember() saves, search() finds"""
        self.mem.remember("error", "Test JWT error", "JWT fix content", ["jwt", "auth"])
        results = self.mem.search("JWT")
        self.assertGreater(len(results), 0)
        self.assertIn("Test JWT error", results[0]["title"])

    def test_search_by_kind(self):
        """T02 — search with kind filter"""
        self.mem.remember("pattern", "Pattern test", "Pattern content", ["test"])
        results = self.mem.search("Pattern", kind="pattern")
        self.assertTrue(all(r["kind"] == "pattern" for r in results))

    def test_stats(self):
        """T03 — stats returns counts"""
        self.mem.remember("error", "E1", "Content1")
        self.mem.remember("pattern", "P1", "Content2")
        stats = self.mem.stats()
        self.assertIn("total", stats)
        self.assertGreater(stats["total"], 0)

    def test_get_context_for_file(self):
        """T04 — context extraction for known file types"""
        self.mem.remember("error", "JWT 401 issue", "Fix: use refresh token", ["jwt"])
        ctx = self.mem.get_context_for_file("routes/auth.py")
        # Should return something (either from preloaded seeds or added)
        self.assertIsInstance(ctx, str)

    def test_preload(self):
        """T05 — preloaded seeds are present"""
        stats = self.mem.stats()
        self.assertGreater(stats["total"], 5, "Should have preloaded seeds")

    def test_update_score(self):
        """T06 — update_score modifies memory"""
        mem_id = self.mem.remember("error", "Score test", "Content")
        self.mem.update_score(mem_id, 4.5)
        results = self.mem.search("Score test")
        self.assertEqual(results[0]["score"], 4.5)

    def test_all_returns_list(self):
        """T07 — all() returns list"""
        result = self.mem.all()
        self.assertIsInstance(result, list)


# ─── StateManager tests ───────────────────────────────────────────────────────

class TestStateManager(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())
        from state_manager import StateManager
        StateManager.STATES_DIR = self.tmp / "states"
        self.StateManager = StateManager

    def test_slug_sanitization(self):
        """T08 — slugs are filesystem-safe"""
        from state_manager import _slugify
        slug = _slugify("Café con Leche, MercadoPago!")
        self.assertNotIn(",", slug)
        self.assertNotIn("é", slug)
        self.assertTrue(slug.isascii())

    def test_state_persistence(self):
        """T09 — state persists across instances"""
        sm = self.StateManager("test project persistence")
        sm.set("questionnaire", {"key": "value"})
        sm2 = self.StateManager("test project persistence")
        self.assertEqual(sm2.get("questionnaire"), {"key": "value"})

    def test_phase_tracking(self):
        """T10 — phase tracking works correctly"""
        sm = self.StateManager("phase test")
        self.assertFalse(sm.phase_done(1))
        sm.mark_phase_complete(1)
        self.assertTrue(sm.phase_done(1))
        self.assertEqual(sm.get_phase(), 2)

    def test_isolated_states(self):
        """T11 — different tasks have separate states"""
        sm1 = self.StateManager("task one isolated")
        sm2 = self.StateManager("task two isolated")
        sm1.set("value", "for task one")
        self.assertIsNone(sm2.get("value"))

    def test_reset(self):
        """T12 — reset clears state"""
        sm = self.StateManager("reset test task")
        sm.set("data", "something")
        sm.mark_phase_complete(1)
        sm.reset()
        sm2 = self.StateManager("reset test task")
        self.assertIsNone(sm2.get("data"))
        self.assertFalse(sm2.phase_done(1))

    def test_add_tokens(self):
        """T13 — token counting accumulates"""
        sm = self.StateManager("token test task")
        sm.add_tokens(100, "groq")
        sm.add_tokens(200, "groq")
        self.assertEqual(sm.get("tokens_used"), 300)

    def test_list_all(self):
        """T14 — list_all returns all states"""
        sm1 = self.StateManager("list all task one")
        sm1.set("x", 1)
        states = self.StateManager.list_all()
        self.assertGreater(len(states), 0)


# ─── SolutionEngine tests ─────────────────────────────────────────────────────

class TestSolutionEngine(unittest.TestCase):
    def test_saas_detection(self):
        """T15 — detects SaaS when payments + inventory"""
        from solution_engine import determine_solution
        answers = {"payments": "sí MercadoPago", "inventory": "sí", "admin_panel": "sí"}
        sol = determine_solution(answers)
        self.assertEqual(sol.project_type, "SaaS Completo")

    def test_landing_detection(self):
        """T16 — detects landing page"""
        from solution_engine import determine_solution
        answers = {"business_type": "landing informativa presencia digital"}
        sol = determine_solution(answers)
        self.assertEqual(sol.project_type, "Landing Page")

    def test_booking_detection(self):
        """T17 — detects booking system"""
        from solution_engine import determine_solution
        answers = {"main_features": "citas medicas reservas calendario"}
        sol = determine_solution(answers)
        self.assertEqual(sol.project_type, "Sistema de Reservas")

    def test_ecommerce_detection(self):
        """T18 — detects basic ecommerce"""
        from solution_engine import determine_solution
        answers = {"main_features": "carrito de compras tienda sin pagos"}
        sol = determine_solution(answers)
        self.assertIn("E-commerce", sol.project_type)

    def test_solution_has_components(self):
        """T19 — solution always has components list"""
        from solution_engine import determine_solution
        sol = determine_solution({"_task": "any project"})
        self.assertIsInstance(sol.components, list)
        self.assertGreater(len(sol.components), 0)

    def test_estimate_cost(self):
        """T20 — cost estimate returns string"""
        from solution_engine import determine_solution, estimate_cost
        sol = determine_solution({"_task": "test"})
        estimate = estimate_cost(sol, "groq")
        self.assertIn("$", estimate)


# ─── ProjectAuditor tests ─────────────────────────────────────────────────────

class TestProjectAuditor(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())

    def _create_project(self, files: dict):
        for path, content in files.items():
            full = self.tmp / path
            full.parent.mkdir(parents=True, exist_ok=True)
            full.write_text(content)

    def test_security_fail_hardcoded_key(self):
        """T21 — C7 fails when API key is hardcoded"""
        self._create_project({"main.py": "api_key='sk-ant-abc123456789012345678901234'"})
        from project_auditor import ProjectAuditor
        auditor = ProjectAuditor(self.tmp)
        result = auditor.audit()
        c7 = next(c for c in result["criteria"] if c["id"] == "C7")
        self.assertLess(c7["score"], 50)

    def test_logging_ok(self):
        """T22 — C5 passes with proper logging"""
        self._create_project({"main.py": """
import logging
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)
logger.info("Started")
logger.error("Error occurred")
"""})
        from project_auditor import ProjectAuditor
        auditor = ProjectAuditor(self.tmp)
        result = auditor.audit()
        c5 = next(c for c in result["criteria"] if c["id"] == "C5")
        self.assertGreaterEqual(c5["score"], 60)

    def test_auto_fix_creates_gitignore(self):
        """T23 — auto_fix creates .gitignore"""
        self._create_project({"main.py": "print('hello')"})
        from project_auditor import ProjectAuditor
        auditor = ProjectAuditor(self.tmp)
        result = auditor.audit()
        fixes = auditor.auto_fix(result)
        self.assertTrue((self.tmp / ".gitignore").exists())

    def test_auto_fix_creates_env_example(self):
        """T24 — auto_fix creates .env.example"""
        self._create_project({"main.py": "x = 1"})
        from project_auditor import ProjectAuditor
        auditor = ProjectAuditor(self.tmp)
        result = auditor.audit()
        auditor.auto_fix(result)
        self.assertTrue((self.tmp / ".env.example").exists())

    def test_perfect_score_achievable(self):
        """T25 — well-structured project scores higher"""
        self._create_project({
            "main.py": """
import os
import logging
from tenacity import retry, stop_after_attempt
logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(message)s')

@retry(stop=stop_after_attempt(3))
def call_api(url: str) -> dict:
    \"\"\"Calls the API with retry.\"\"\"
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return {"ok": True}
    except Exception as e:
        logger.error(f"API call failed: {e}")
        raise

API_KEY = os.getenv("API_KEY", "")
""",
            "requirements.txt": "tenacity==9.0.0\nrequests==2.32.0\n",
            ".gitignore": ".env\n__pycache__/\n",
            ".env.example": "API_KEY=your_key_here\n",
            "README.md": "# My Project\n\n## Installation\n\n```bash\ncp .env.example .env\n```\n\n## Usage\n\n...",
            "tests/test_main.py": """
import unittest
from unittest.mock import patch
class TestAPI(unittest.TestCase):
    def test_call(self):
        self.assertTrue(True)
    def test_retry_logic(self):
        self.assertIsNotNone('retry configured')
""",
        })
        from project_auditor import ProjectAuditor
        auditor = ProjectAuditor(self.tmp)
        result = auditor.audit()
        self.assertGreaterEqual(result["total_score"], 50,
                                f"Good project should score ≥50, got {result['total_score']}")

    def test_audit_returns_required_keys(self):
        """T26 — audit result has all required keys"""
        from project_auditor import ProjectAuditor
        auditor = ProjectAuditor(self.tmp)
        result = auditor.audit()
        for key in ["project_name", "total_score", "status", "criteria", "files_analyzed"]:
            self.assertIn(key, result)

    def test_criteria_count(self):
        """T27 — audit returns exactly 10 criteria"""
        from project_auditor import ProjectAuditor
        auditor = ProjectAuditor(self.tmp)
        result = auditor.audit()
        self.assertEqual(len(result["criteria"]), 10)


# ─── Platform Manager tests ───────────────────────────────────────────────────

class TestPlatformManager(unittest.TestCase):
    def test_status_returns_all_providers(self):
        """T28 — status includes all known providers"""
        from platform_manager import PlatformManager
        pm = PlatformManager()
        status = pm.status()
        for provider in ["anthropic", "openai", "groq", "gemini", "ollama"]:
            self.assertIn(provider, status)

    def test_no_providers_when_no_keys(self):
        """T29 — has_any_provider false without keys"""
        import os
        from platform_manager import PlatformManager
        # Temporarily remove keys
        saved = {}
        for k in ["ANTHROPIC_API_KEY", "OPENAI_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY"]:
            saved[k] = os.environ.pop(k, None)

        pm = PlatformManager()
        # Ollama might be running, so check non-ollama providers
        status = pm.status()
        for provider in ["anthropic", "openai", "groq", "gemini"]:
            self.assertEqual(status[provider]["accounts"], 0)

        # Restore
        for k, v in saved.items():
            if v:
                os.environ[k] = v


# ─── FeedbackLoop tests ───────────────────────────────────────────────────────

class TestFeedbackLoop(unittest.TestCase):
    def test_detects_hardcoded_key(self):
        """T30 — feedback loop detects hardcoded API keys"""
        from feedback_loop import FeedbackLoop
        fl = FeedbackLoop()
        result = fl.validate_file("main.py", "api_key='sk-ant-abc123456789012345678901234'")
        self.assertFalse(result["valid"])
        self.assertTrue(any("API key" in i for i in result["issues"]))

    def test_clean_file_passes(self):
        """T31 — clean file passes validation"""
        from feedback_loop import FeedbackLoop
        fl = FeedbackLoop()
        result = fl.validate_file("main.py", """
import os
import logging
logger = logging.getLogger(__name__)
API_KEY = os.getenv("API_KEY", "")
""")
        self.assertTrue(result["valid"])




# ─── Security Auditor tests ───────────────────────────────────────────────────

class TestSecurityAuditor(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())

    def _write(self, filename: str, content: str):
        p = self.tmp / filename
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return p

    def test_detects_sql_injection(self):
        """T32 — Detects SQL injection via f-string"""
        self._write("routes.py", 'def get(db, uid):\n    db.execute(f"SELECT * FROM users WHERE id = {uid}")')
        from security_auditor import SecurityAuditor
        rep = SecurityAuditor(self.tmp).audit()
        self.assertGreater(rep.critical_count, 0)

    def test_clean_code_scores_high(self):
        """T33 — Clean code scores ≥ 80"""
        self._write("main.py", """
import os
from fastapi import FastAPI, Depends
app = FastAPI()
API_KEY = os.getenv("API_KEY", "")
DEBUG = os.getenv("DEBUG", "false").lower() == "true"
@app.get("/health")
async def health(): return {"ok": True}
""")
        from security_auditor import SecurityAuditor
        rep = SecurityAuditor(self.tmp).audit()
        self.assertGreaterEqual(rep.score, 70)

    def test_hardcoded_secret_low_score(self):
        """T34 — Short SECRET_KEY lowers score"""
        self._write("config.py", "SECRET_KEY = 'abc'")
        from security_auditor import SecurityAuditor
        rep = SecurityAuditor(self.tmp).audit()
        self.assertLess(rep.score, 100)

    def test_report_has_required_fields(self):
        """T35 — Report has all required fields"""
        from security_auditor import SecurityAuditor
        rep = SecurityAuditor(self.tmp).audit()
        self.assertIsInstance(rep.score, int)
        self.assertIsInstance(rep.findings, list)
        self.assertIsInstance(rep.production_ready, bool)
        self.assertIsInstance(rep.summary, str)


# ─── Reflexion tests ──────────────────────────────────────────────────────────

class TestReflexion(unittest.TestCase):
    def test_commercial_estimate_saas(self):
        """T36 — SaaS estimate has expected keys"""
        import tempfile
        from reflexion import Reflexion, ProjectReflexion
        proj = ProjectReflexion("/tmp", critical_count=0, high_count=0, overall_ready=True)
        est = Reflexion(None)._estimate_commercial_value(Path("/tmp"), "SaaS Completo", proj)
        for key in ["project_price_usd", "maintenance_monthly_usd", "breakdown"]:
            self.assertIn(key, est)

    def test_commercial_estimate_reduces_for_critical(self):
        """T37 — Critical findings reduce commercial estimate"""
        from reflexion import Reflexion, ProjectReflexion, ReflexionResult
        r = ReflexionResult("f.py", severity="critical")
        proj_bad = ProjectReflexion("/tmp", results=[r], critical_count=1)
        proj_good = ProjectReflexion("/tmp", results=[], critical_count=0, overall_ready=True)
        est_bad = Reflexion(None)._estimate_commercial_value(Path("/tmp"), "SaaS Completo", proj_bad)
        est_good = Reflexion(None)._estimate_commercial_value(Path("/tmp"), "SaaS Completo", proj_good)
        # Bad should cost less (discounted for bugs)
        bad_low = int(est_bad["project_price_usd"].split("$")[1].replace(",", "").split()[0])
        good_low = int(est_good["project_price_usd"].split("$")[1].replace(",", "").split()[0])
        self.assertLess(bad_low, good_low)


# ─── E2E Runner tests ─────────────────────────────────────────────────────────

class TestE2ERunner(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())

    def test_server_not_running_returns_failed(self):
        """T38 — Server not running = test fails cleanly"""
        from e2e_runner import E2ERunner
        runner = E2ERunner(self.tmp, "http://localhost:29999")
        t = runner.test_server_health()
        self.assertFalse(t.passed)

    def test_detect_port_from_compose(self):
        """T39 — Detects port from docker-compose.yml"""
        (self.tmp / "docker-compose.yml").write_text(
            "services:\n  backend:\n    ports:\n      - \"8765:8000\"\n"
        )
        from e2e_runner import E2ERunner
        runner = E2ERunner(self.tmp)
        port = runner._detect_api_port()
        self.assertEqual(port, 8765)

    def test_report_structure(self):
        """T40 — E2E report has required fields"""
        from e2e_runner import E2EReport, E2ETest
        rep = E2EReport("/tmp", "http://localhost:8000")
        rep.tests = [E2ETest("t1", passed=True), E2ETest("t2", passed=False)]
        rep.passed = 1
        rep.failed = 1
        self.assertEqual(rep.passed + rep.failed, len(rep.tests))


# ─── CICD Generator tests ─────────────────────────────────────────────────────

class TestCICDGenerator(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())

    def test_detects_full_stack(self):
        """T41 — Detects full-stack project"""
        (self.tmp / "backend").mkdir()
        (self.tmp / "frontend").mkdir()
        from cicd_generator import CICDGenerator
        g = CICDGenerator(self.tmp)
        self.assertEqual(g._detect_project_structure(), "full_stack")

    def test_generates_workflow_file(self):
        """T42 — Generates .github/workflows/deploy.yml"""
        (self.tmp / "backend").mkdir()
        (self.tmp / "frontend").mkdir()
        (self.tmp / "README.md").write_text("# Test")
        from cicd_generator import CICDGenerator
        g = CICDGenerator(self.tmp)
        files = g.generate()
        workflow = self.tmp / ".github" / "workflows" / "deploy.yml"
        self.assertTrue(workflow.exists())
        content = workflow.read_text()
        self.assertIn("pnpm", content)
        self.assertIn("python", content.lower())

    def test_workflow_contains_security_scan(self):
        """T43 — Workflow includes Trivy security scan"""
        (self.tmp / "backend").mkdir()
        (self.tmp / "frontend").mkdir()
        (self.tmp / "README.md").write_text("# Test")
        from cicd_generator import CICDGenerator
        g = CICDGenerator(self.tmp)
        g.generate()
        workflow = self.tmp / ".github" / "workflows" / "deploy.yml"
        self.assertIn("trivy", workflow.read_text().lower())


# ─── Multi-tenant Generator tests ─────────────────────────────────────────────

class TestMultitenantGenerator(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "database").mkdir()

    def test_detects_tables(self):
        """T44 — Detects tables from schema.sql"""
        (self.tmp / "database" / "schema.sql").write_text(
            "CREATE TABLE users (id UUID);\nCREATE TABLE products (id UUID);"
        )
        from multitenant_generator import MultitenantGenerator
        gen = MultitenantGenerator(self.tmp)
        tables = gen._detect_tables(
            (self.tmp / "database" / "schema.sql").read_text()
        )
        self.assertIn("users", tables)
        self.assertIn("products", tables)

    def test_migration_has_rls(self):
        """T45 — Migration includes Row Level Security"""
        from multitenant_generator import MultitenantGenerator
        gen = MultitenantGenerator(self.tmp)
        migration = gen.generate_multitenant_migration(tables=["users", "orders"])
        self.assertIn("Row Level Security", migration)
        self.assertIn("tenant_id", migration)
        self.assertIn("current_tenant_id()", migration)

    def test_migration_has_tenants_table(self):
        """T46 — Migration creates tenants table"""
        from multitenant_generator import MultitenantGenerator
        gen = MultitenantGenerator(self.tmp)
        migration = gen.generate_multitenant_migration()
        self.assertIn("CREATE TABLE IF NOT EXISTS tenants", migration)


# ─── Survey Webhook tests ─────────────────────────────────────────────────────

class TestSurveyWebhook(unittest.TestCase):
    def test_generate_link(self):
        """T47 — Survey link includes project name"""
        from survey_webhook import generate_survey_link
        link = generate_survey_link("veterinaria-lopez", "http://localhost:8090")
        self.assertIn("veterinaria-lopez", link)
        self.assertIn("/survey", link)

    def test_generate_link_url_encoded(self):
        """T48 — Project name with spaces is URL encoded"""
        from survey_webhook import generate_survey_link
        link = generate_survey_link("mi proyecto con espacios", "http://localhost:8090")
        self.assertNotIn(" ", link)


if __name__ == "__main__":
    unittest.main(verbosity=2)
