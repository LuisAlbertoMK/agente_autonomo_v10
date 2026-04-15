"""
agent_runner.py — Orquestador principal — 6+1 fases
Agente Autónomo IA v10.0 · Marzo 2026
"""
import os
import sys
import json
import time
import signal
import logging
import argparse
from pathlib import Path
from datetime import datetime
from typing import Optional

# Configure logging
LOG_DIR = Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(LOG_DIR / "agent.log"),
    ]
)
logger = logging.getLogger(__name__)

OUTPUTS_DIR = Path(__file__).parent / "outputs"
OUTPUTS_DIR.mkdir(exist_ok=True)


def print_header():
    print("""
╔══════════════════════════════════════════════════════════════╗
║         🤖 Agente Autónomo IA v10.0 · Marzo 2026             ║
║         Paradigma Karpathy · Ubuntu 24.04 · Ryzen 7 3700U   ║
╚══════════════════════════════════════════════════════════════╝
""")


def print_phase(n: int, name: str, status: str = "▶"):
    icons = {"▶": "⚡", "✅": "✅", "⏭": "⏭", "❌": "❌"}
    icon = icons.get(status, "•")
    print(f"\n{icon} FASE {n}: {name}")
    print("-" * 50)


class AgentRunner:
    def __init__(self):
        from platform_manager import PlatformManager
        from memory import AgentMemory

        self.pm = PlatformManager()
        self.memory = AgentMemory()
        self.state = None
        self.project_dir = None
        self._checkpoint_requested = False
        self._ensure_ollama()
        self._start_ide_monitor()
        self._register_signal_handlers()

    def _register_signal_handlers(self):
        """S2 — Graceful shutdown: guarda checkpoint en Ctrl+C / SIGTERM."""
        def _handler(signum, frame):
            if self.state:
                self._save_checkpoint()
                print("\n⚡ Checkpoint guardado. Retoma con: python agent_runner.py (sin --reset)")
            sys.exit(0)
        signal.signal(signal.SIGINT, _handler)
        signal.signal(signal.SIGTERM, _handler)

    def _save_checkpoint(self):
        """Persiste el estado actual completo antes de salir."""
        try:
            if self.state:
                self.state.set("_checkpoint", {
                    "saved_at": int(time.time()),
                    "project_dir": str(self.project_dir) if self.project_dir else "",
                })
                logger.info("[CHECKPOINT] Estado guardado exitosamente")
        except Exception as e:
            logger.warning(f"[CHECKPOINT] No se pudo guardar: {e}")

    def _has_checkpoint(self, task: str) -> bool:
        """Verifica si existe un checkpoint previo para esta tarea."""
        try:
            from state_manager import StateManager
            sm = StateManager(task)
            cp = sm.get("_checkpoint")
            return cp is not None
        except Exception:
            return False

    def _start_ide_monitor(self):
        """Start background IDE/resource monitor as daemon."""
        if os.getenv("AGENT_NO_PAUSE", ""):
            logger.debug("IDE monitor disabled via AGENT_NO_PAUSE")
            return
        try:
            from ide_detector import start_background_monitor
            start_background_monitor()
            logger.debug("IDE monitor started")
        except Exception as e:
            logger.debug(f"IDE monitor skipped: {e}")

    def _ensure_ollama(self):
        """Auto-start Ollama and download best model if needed."""
        try:
            from ollama_manager import ensure_model, is_running
            if not is_running():
                logger.debug("Ollama not running, attempting auto-start...")
                ensure_model(auto_download=True)
            else:
                # Just ensure we have a good model
                from ollama_manager import get_installed_models, get_best_model_for_system
                if not get_installed_models():
                    best = get_best_model_for_system()
                    if best and not best.get("already_installed"):
                        print(f"  🤖 Ollama: descargando modelo recomendado ({best['name']})...")
                        ensure_model(auto_download=True)
        except Exception as e:
            logger.debug(f"Ollama auto-start skipped: {e}")

    # ─── FASE -1: Domain Research ────────────────────────────────────────────
    def phase_minus1_research(self, task: str):
        print_phase(-1, "Investigación del dominio (web + LLM)")

        from state_manager import _slugify
        domain = _slugify(task).split("_")[0]

        saved = self.state.get("domain_context")
        if saved:
            print("  ✅ Investigación previa cargada")
            try:
                from research_agent import DomainContext
                return DomainContext(**{k: v for k, v in saved.items() if k != "raw_research"})
            except Exception:
                pass

        try:
            from research_agent import ResearchAgent
            from search_manager import SearchManager
            sm = SearchManager()
            ra = ResearchAgent(self.pm, sm)
            ctx = ra.research(task, domain)
            self.state.set("domain_context", ctx.to_dict())
            self.state.mark_phase_complete(-1)
            print(f"\n  ✅ Dominio: {ctx.domain}")
            if ctx.typical_services:
                print(f"  📋 Servicios: {', '.join(ctx.typical_services[:3])}")
            mobile_msg = ("Sí — " + ctx.mobile_reason) if ctx.mobile_needed else "No necesaria"
            print(f"  📱 App móvil: {mobile_msg}")
            return ctx
        except Exception as e:
            logger.warning(f"Research phase failed: {e} — continuing without research")
            self.state.mark_phase_complete(-1)
            return None

    # ─── FASE 0: Verify platforms ───────────────────────────────────────────
    def phase0_verify_platforms(self) -> bool:
        print_phase(0, "Verificar plataformas de IA")

        status = self.pm.status()
        available = self.pm.available_providers()

        for provider, info in status.items():
            icon = "✅" if info["accounts"] > 0 else "❌"
            accts = info["accounts"]
            cooldown = " (cooldown)" if info["in_cooldown"] else ""
            print(f"  {icon} {provider}: {accts} cuenta(s){cooldown}")

        if not available:
            print("\n❌ Sin API keys configuradas.")
            print("   Agrega al menos una en .env:")
            print("   GROQ_API_KEY=gsk_... (gratis en console.groq.com)")
            print("   GEMINI_API_KEY=AIza... (gratis en aistudio.google.com)")
            return False

        print(f"\n✅ Proveedores disponibles: {', '.join(available)}")
        return True

    # ─── FASE 1: Questionnaire ───────────────────────────────────────────────
    def phase1_questionnaire(self, task: str, interactive: bool = True, brief=None) -> dict:
        print_phase(1, "Cuestionario interactivo")

        saved = self.state.get("questionnaire", {})
        if saved:
            print("  ✅ Respuestas previas cargadas desde estado")
            return saved

        from questionnaire import Questionnaire
        q = Questionnaire(task, {})

        if interactive and sys.stdin.isatty():
            answers = q.run()
        else:
            # Non-interactive: extract from task description + brief features
            print("  ℹ️  Modo no-interactivo: extrayendo contexto de la descripción")
            answers = q.run_from_task(brief=brief)

        self.state.set("questionnaire", answers)
        self.state.mark_phase_complete(1)
        return answers

    # ─── FASE 2: Determine solution ──────────────────────────────────────────
    def phase2_solution(self, task: str, answers: dict, domain_ctx=None, brief=None, interactive: bool = True) -> object:
        print_phase(2, "Determinar solución + arquitectura inteligente")

        # Try architecture_agent first (uses research context)
        solution = None
        try:
            if domain_ctx:
                from architecture_agent import ArchitectureAgent
                arch_agent = ArchitectureAgent(self.pm)
                arch_decision = arch_agent.decide(task, domain_ctx, answers)

                # Convert ArchitectureDecision → compatible solution object
                from solution_engine import determine_solution, STACKS, ProjectSolution
                combined = {**answers, "_task": task}
                solution = determine_solution(combined)
                # Enrich with architecture agent decisions
                solution.components = arch_decision.total_components()
                solution.stack = arch_decision.project_type
                solution.stack_detail = arch_decision.stack
                solution.description = (
                    f"{solution.description}\n"
                    f"App móvil: {'Sí (' + arch_decision.mobile_type + ')' if arch_decision.needs_mobile else 'No'}\n"
                    f"Justificación: {arch_decision.rationale}"
                )
        except Exception as e:
            logger.warning(f"Architecture agent failed: {e} — using solution_engine")

        if not solution:
            from solution_engine import determine_solution
            combined = {**answers, "_task": task}
            solution = determine_solution(combined)

        available = self.pm.available_providers()
        provider = available[0] if available else "groq"

        from solution_engine import estimate_cost
        estimate = estimate_cost(solution, provider)
        print(f"\n{estimate}")

        # Cost estimator with approval before spending tokens
        try:
            from cost_estimator import CostEstimator
            ce = CostEstimator(self.pm)
            complexity = getattr(brief, 'complexity', 'medium') if brief else 'medium'
            est = ce.estimate(solution, brief, complexity)
            approved = ce.request_approval(est, interactive=interactive)
            if not approved:
                print("  Generación cancelada por el usuario.")
                import sys; sys.exit(0)
        except Exception as e:
            logger.debug(f"Cost estimator: {e}")

        # Load long-term domain memory
        try:
            from project_memory import ProjectLongTermMemory
            ltm = ProjectLongTermMemory()
            if domain_ctx:
                domain_patterns = ltm.context_for_generation(domain_ctx.domain)
                if domain_patterns:
                    self.state.set("domain_patterns", domain_patterns)
                    print(f"  🧠 {len(ltm.get_patterns_for_domain(domain_ctx.domain))} patrones del dominio cargados")
        except Exception as e:
            logger.debug(f"LTM: {e}")

        # Ask for confirmation in interactive mode
        if interactive and sys.stdin.isatty():
            confirm = input("\n¿Proceder con la generación? (s/n) [s]: ").strip().lower()
            if confirm == "n":
                print("Generación cancelada.")
                sys.exit(0)

        self.state.set("solution", {
            "project_type": solution.project_type,
            "stack": solution.stack,
            "components": solution.components,
            "description": solution.description,
        })
        self.state.mark_phase_complete(2)
        return solution

    # ─── FASE 3: Generate project ─────────────────────────────────────────────
    def phase3_generate(self, task: str, solution, answers: dict, domain_ctx=None) -> list:
        # Reset provider cooldowns so earlier phase failures don't block generation
        self.pm.reset_cooldowns()
        print_phase(3, "Generar proyecto")

        # Check if partially done
        existing_files = self.state.get("generated_files", [])
        if existing_files:
            print(f"  ℹ️  {len(existing_files)} archivos ya generados, continuando...")

        project_slug = self.state.slug
        project_dir = OUTPUTS_DIR / project_slug
        project_dir.mkdir(parents=True, exist_ok=True)
        self.project_dir = project_dir

        from code_generator import CodeGenerator
        # Build context_builder for cross-file coherence
        ctx_builder = None
        try:
            from context_builder import ContextBuilder
            saved_brief_dict = self.state.get("brief")
            saved_brief = None
            if saved_brief_dict:
                from prompt_optimizer import OptimizedBrief
                saved_brief = OptimizedBrief(**{
                    k: v for k, v in saved_brief_dict.items()
                    if k in OptimizedBrief.__dataclass_fields__
                })
            ctx_builder = ContextBuilder(
                solution, answers,
                domain_ctx=domain_ctx,
                brief=saved_brief
            )
        except Exception as e:
            logger.debug(f"Context builder: {e}")

        domain_patterns_str = self.state.get("domain_patterns", "")
        gen = CodeGenerator(self.pm, project_dir, solution.project_type,
                           context_builder=ctx_builder,
                           domain_patterns=domain_patterns_str)
        gen.generated_files = existing_files.copy()

        # Filter components already done
        done_names = set(Path(f).name for f in existing_files)
        remaining = [c for c in solution.components
                    if Path(c).name not in done_names]

        # Use parallel orchestrator for large projects (>8 components)
        use_parallel = len(remaining) > 8
        if use_parallel:
            try:
                from orchestrator_parallel import ParallelOrchestrator
                orch = ParallelOrchestrator(self.pm, project_dir, solution.project_type)
                logger.info(f"Using parallel orchestrator for {len(remaining)} components")
            except Exception:
                use_parallel = False

        if not remaining:
            print(f"  ✅ Todos los componentes ya generados")
            return existing_files

        total = len(remaining)
        print(f"  Generando {total} componentes...")

        def on_progress(component, i, total):
            bar = "█" * (i * 20 // total) + "░" * (20 - i * 20 // total)
            print(f"  [{bar}] {i}/{total} {component}", end="\r")

        for i, component in enumerate(remaining):
            on_progress(component, i + 1, total)
            path = gen.generate_file(
                component,
                f"Proyecto: {solution.project_type}\nStack: {solution.stack}\n{solution.description}",
                f"Task: {task}"
            )
            if path:
                all_files = self.state.get("generated_files", [])
                all_files.append(path)
                self.state.set("generated_files", all_files)

                result = self.pm.status()
                total_tokens = sum(v.get("tokens_used", 0) for v in result.values())
                self.state.set("tokens_used", total_tokens)

        generated_count = len(gen.generated_files)
        failed_count = len(gen._failed_files)

        if generated_count == 0:
            print(f"\n  ❌ ERROR: No se pudo generar ningún archivo ({failed_count} fallaron)")
            print(f"  Posibles causas:")
            print(f"    - Ollama no está corriendo o el modelo no está instalado")
            print(f"    - API keys no configuradas en .env")
            print(f"    - Límite de rate excedido en el proveedor")
            print(f"\n  Verificar con: curl http://localhost:11434/api/tags")
            print(f"  O configurar API keys en .env (GROQ_API_KEY, GEMINI_API_KEY)")
            # Do NOT mark phase 3 as complete so it can be retried
            return []

        if failed_count > 0:
            print(f"\n  ⚠️  Generación parcial: {generated_count} OK, {failed_count} fallaron")
            for f in gen._failed_files:
                print(f"    ❌ {f}")
        else:
            print(f"\n  ✅ Generación completa: {generated_count} archivos")

        self.state.mark_phase_complete(3)
        return gen.generated_files

    # ─── FASE 4: Audit ────────────────────────────────────────────────────────
    def phase4_audit(self) -> dict:
        print_phase(4, "Auditoría de calidad 10 criterios")

        from project_auditor import ProjectAuditor

        auditor = ProjectAuditor(self.project_dir)
        result = auditor.audit()
        score = result["total_score"]

        print(f"\n  📊 Score: {score}/100 — {result['status']}")

        for c in result["criteria"]:
            icon = "✅" if c["status"] == "CUMPLE" else ("⚠️" if c["status"] == "PARCIAL" else "❌")
            fix = " 🔧" if c["fix_available"] else ""
            print(f"  {icon} {c['id']} {c['name']}: {c['score']}/100{fix}")

        if score < 60:
            print(f"\n  ⚠️  Score < 60 — Aplicando correcciones automáticas...")
            fixes = auditor.auto_fix(result)
            for fix in fixes:
                print(f"  🔧 {fix}")

            # Re-audit
            auditor2 = ProjectAuditor(self.project_dir)
            result2 = auditor2.audit()
            print(f"\n  📊 Score tras correcciones: {result2['total_score']}/100")
            result = result2

        self.state.set("audit_score", result["total_score"])
        self.state.set("audit_result", result)
        self.state.mark_phase_complete(4)
        return result

    # ─── FASE 5: Final result ─────────────────────────────────────────────────
    def phase5_final_result(self, task: str, solution, audit: dict) -> str:
        print_phase(5, "Resultado final")

        score = audit.get("total_score", 0)
        files = self.state.get("generated_files", [])
        tokens = self.state.get("tokens_used", 0)

        # Generate RESULTADO_FINAL.md
        resultado_path = self.project_dir / "RESULTADO_FINAL.md"

        strengths = "\n".join(f"- ✓ {s}" for s in audit.get("strengths", []))
        improvements = "\n".join(f"- 💡 {s}" for s in audit.get("improvements", []))

        criteria_table = "| Criterio | Score | Estado |\n|---|---|---|\n"
        for c in audit.get("criteria", []):
            icon = "✅" if c["status"] == "CUMPLE" else ("⚠️" if c["status"] == "PARCIAL" else "❌")
            criteria_table += f"| {c['name']} | {c['score']}/100 | {icon} |\n"

        files_list = "\n".join(f"- `{Path(f).relative_to(self.project_dir)}`"
                               for f in files if Path(f).exists())

        content = f"""# 🚀 {task} — Resultado Final

**Generado:** {datetime.now().strftime('%Y-%m-%d %H:%M')}  
**Stack:** {solution.stack}  
**Score de calidad:** {score}/100  
**Tokens utilizados:** {tokens:,}  

---

## Arquitectura

{solution.description}

**Stack tecnológico:**
{chr(10).join(f'- **{k}**: {v}' for k, v in (solution.stack_detail or {}).items())}

---

## Instalación

```bash
# 1. Configurar variables de entorno
cp .env.example .env
nano .env  # Completar con tus API keys

# 2. Levantar con Docker
docker-compose up -d

# 3. Verificar
curl http://localhost:8000/health
```

---

## Auditoría de calidad

{criteria_table}

### Fortalezas
{strengths or '— (ninguna detectada)'}

### Mejoras sugeridas
{improvements or '— (ninguna)'}

---

## Archivos generados

{files_list}

---
*Agente Autónomo IA v10.0 · Karpathy Paradigm · {datetime.now().strftime('%B %Y')}*
"""

        resultado_path.write_text(content)
        print(f"\n  📄 RESULTADO_FINAL.md guardado en:")
        print(f"     {resultado_path}")

        self.state.mark_phase_complete(5)
        return str(resultado_path)

    # ─── FASE 6: Publish to GitHub ────────────────────────────────────────────
    def phase6_github(self, task: str, solution) -> Optional[str]:
        print_phase(6, "Publicar en GitHub (opcional)")

        from github_publisher import GitHubPublisher
        publisher = GitHubPublisher()

        if not publisher.is_configured():
            print("  ℹ️  GITHUB_TOKEN no configurado — saltando Fase 6")
            print("  Para activarla: agregar GITHUB_TOKEN=ghp_... en .env")
            return None

        try:
            url = publisher.publish_project(
                self.project_dir,
                repo_name=self.state.slug,
                description=f"{solution.project_type} — {task[:100]}"
            )
            self.state.set("github_url", url)
            print(f"\n  ✅ Publicado: {url}")
            print(f"  🔗 Conectar a Vercel: vercel.com/new → importar {url}")
            self.state.mark_phase_complete(6)
            return url
        except Exception as e:
            logger.warning(f"Phase 6 failed: {e}")
            print(f"  ⚠️  No se pudo publicar: {e}")
            return None

    # ─── Main run ─────────────────────────────────────────────────────────────
    def run(self, task: str, reset: bool = False, interactive: bool = True):
        print_header()

        # Load state
        from state_manager import StateManager
        self.state = StateManager(task)

        if reset:
            print(f"🔄 Reseteando estado para: {task}\n")
            self.state.reset()
            self.state = StateManager(task)

        # FASE -2: Prompt Optimizer (convierte input vago en brief detallado)
        brief = None
        # Sanitizar input del usuario antes de cualquier procesamiento
        try:
            from prompt_injection_guard import sanitize as _guard_sanitize
            task = _guard_sanitize(task, source="user_input")
        except Exception:
            pass
        # Audit log: input del usuario
        try:
            from audit_logger import audit_log
            audit_log().log_user_input(task, self.state.slug if self.state else "unknown")
        except Exception:
            pass
        try:
            from prompt_optimizer import PromptOptimizer
            from search_manager import SearchManager
            optimizer = PromptOptimizer(self.pm, SearchManager())
            brief = optimizer.optimize(task)
            # Use optimized task for slug and display, keep original for state key
            if brief and brief.optimized_task:
                # Store brief in state
                self.state.set("brief", brief.__dict__)
                # Update display task with enriched version
                task_display = brief.optimized_task[:80]
            else:
                task_display = task
        except Exception as e:
            logger.debug(f"Prompt optimizer: {e}")
            task_display = task
            brief = None

        print(f"📋 Tarea: {task_display}")
        print(f"📁 Slug: {self.state.slug}\n")

        # FASE -1: Research domain
        domain_ctx = None
        if not self.state.phase_done(-1):
            domain_ctx = self.phase_minus1_research(task)
        else:
            saved_ctx = self.state.get("domain_context")
            if saved_ctx:
                try:
                    from research_agent import DomainContext
                    domain_ctx = DomainContext(**{k: v for k, v in saved_ctx.items() if k != "raw_research"})
                except Exception:
                    pass
            print_phase(-1, "Investigación", "⏭")
            print("  ✅ Dominio ya investigado")

        # FASE 0 — always runs
        if not self.phase0_verify_platforms():
            return

        # FASE 1
        if not self.state.phase_done(1):
            answers = self.phase1_questionnaire(task, interactive, brief=brief)
        else:
            answers = self.state.get("questionnaire", {})
            print_phase(1, "Cuestionario", "⏭")
            print("  ✅ Ya completado (cargado de estado)")

        # FASE 2: Architecture decision enriched with research
        if not self.state.phase_done(2):
            solution = self.phase2_solution(task, answers, domain_ctx, brief, interactive)
        else:
            from solution_engine import determine_solution
            combined = {**answers, "_task": task}
            solution = determine_solution(combined)
            print_phase(2, "Solución", "⏭")
            saved = self.state.get("solution", {})
            print(f"  ✅ {saved.get('project_type', 'Cargado de estado')}")

        # Architecture checkpoint — show plan before generating
        if not self.state.phase_done(3) and sys.stdin.isatty():
            print(f"\n{'─'*50}")
            print(f"📐 PLAN DE ARQUITECTURA")
            print(f"{'─'*50}")
            print(f"  Tipo:       {solution.project_type}")
            print(f"  Stack:      {getattr(solution, 'stack', 'N/A')}")
            print(f"  Archivos:   {len(getattr(solution, 'components', []))}")
            mobile = getattr(solution, 'stack_detail', {}).get('mobile', '')
            if mobile:
                print(f"  Móvil:      {mobile}")
            try:
                confirm = input("\n  ¿Proceder con esta arquitectura? [S/n]: ").strip().lower()
                if confirm == 'n':
                    print("  Escribe lo que cambiarías:")
                    feedback = input("  → ").strip()
                    if feedback:
                        self.state.set("architecture_feedback", feedback)
                        print("  Feedback guardado. Re-ejecuta para aplicar cambios.")
                        return
            except (EOFError, KeyboardInterrupt):
                pass  # Non-interactive mode

        # FASE 3: Generate
        if not self.state.phase_done(3):
            files = self.phase3_generate(task, solution, answers, domain_ctx)
            if not files:
                print("\n❌ Generación falló — no se puede continuar sin archivos.")
                print("   Soluciona el problema y re-ejecuta (el estado se preserva).\n")
                return
        else:
            files = self.state.get("generated_files", [])
            self.project_dir = OUTPUTS_DIR / self.state.slug
            print_phase(3, "Generación", "⏭")
            print(f"  ✅ {len(files)} archivos ya generados")

        if not self.project_dir:
            self.project_dir = OUTPUTS_DIR / self.state.slug

        # FASE 3.5: Install dependencies (pnpm + pip + docker check)
        print_phase(3, "Instalando dependencias", "▶")
        try:
            from dependency_installer import DependencyInstaller
            installer = DependencyInstaller(self.project_dir)
            install_report = installer.install_all()
            print(installer.report_summary(install_report))
        except Exception as e:
            print(f"  ⚠️  Instalación de dependencias: {e}")

        # FASE 4: Static audit
        if not self.state.phase_done(4):
            audit = self.phase4_audit()
        else:
            audit = self.state.get("audit_result", {})
            print_phase(4, "Auditoría estática", "⏭")
            print(f"  ✅ Score: {self.state.get('audit_score', 0)}/100")

        # FASE 4.5: Real execution tests
        print_phase(4, "Tests de ejecución real", "▶")
        test_report_dict = {}
        try:
            from test_runner import TestRunner
            runner = TestRunner(self.project_dir)
            test_report = runner.run()
            test_report_dict = test_report.to_dict()
            self.state.set("test_report", test_report_dict)

            # FASE 4.6: Error solving if tests failed
            if not test_report.overall_pass and test_report.errors_found:
                print_phase(4, "Error Solver — hasta 100 intentos Karpathy", "▶")
                try:
                    from project_error_solver import ProjectErrorSolver
                    solver = ProjectErrorSolver(self.pm, self.project_dir)
                    solve_summary = solver.solve(max_attempts=100)
                    self.state.set("error_solve_summary", solve_summary)
                except Exception as e:
                    print(f"  ⚠️  Error solver: {e}")
        except Exception as e:
            print(f"  ⚠️  Test runner: {e}")

        # FASE 4.7: LLM Code Review (Reflexion)
        print_phase(4, "Code Review por LLM (Reflexion)", "▶")
        try:
            from reflexion import Reflexion
            reflex = Reflexion(self.pm)
            proj_type = self.state.get("solution", {}).get("project_type", "")
            reflexion_result = reflex.review_project(self.project_dir, proj_type)
            self.state.set("reflexion_summary", reflexion_result.summary)
            self.state.set("commercial_estimate", reflexion_result.commercial_estimate)
            print(f"  {reflexion_result.summary}")
            if reflexion_result.commercial_estimate:
                est = reflexion_result.commercial_estimate
                print(f"  💰 Valor comercial: {est.get('project_price_usd','?')} USD")
        except Exception as e:
            logger.warning(f"Reflexion: {e}")

        # FASE 4.8: OWASP Security Audit
        print_phase(4, "Auditoría de seguridad OWASP", "▶")
        security_report = None
        try:
            from security_auditor import SecurityAuditor
            sec = SecurityAuditor(self.project_dir)
            security_report = sec.audit()
            self.state.set("security_score", security_report.score)
            if security_report.critical_blocks_deploy:
                print(f"  🔴 CRÍTICO: {security_report.critical_count} problema(s) bloquean deploy")
        except Exception as e:
            logger.warning(f"Security audit: {e}")

        # FASE 4.9: E2E Tests
        print_phase(4, "Tests E2E (usuario real simulado)", "▶")
        try:
            from e2e_runner import E2ERunner
            e2e = E2ERunner(self.project_dir)
            e2e_report = e2e.run()
            self.state.set("e2e_summary", e2e_report.summary)
        except Exception as e:
            logger.debug(f"E2E runner: {e}")

        # Log agent feedback
        try:
            from agent_feedback_logger import AgentFeedbackLogger
            afl = AgentFeedbackLogger()
            afl.from_audit_result(audit, self.state.slug)
            if test_report_dict:
                afl.from_test_report(test_report_dict, self.state.slug)
        except Exception as e:
            logger.debug(f"Feedback logger: {e}")

        # DRIFT CHECK: Verificar alineamiento brief↔proyecto antes del veredicto
        try:
            from drift_detector import check_drift
            brief_data = self.state.get('brief') if self.state else {}
            if brief_data and self.project_dir:
                drift = check_drift(brief_data, self.project_dir,
                                    self.state.slug if self.state else 'unknown')
                if drift.drift_detected:
                    print(f'\n{drift.recommendation}\n')
        except Exception as e:
            logger.debug(f'Drift detector: {e}')

        # FASE 5: Final result
        if not self.state.phase_done(5):
            self.phase5_final_result(task, solution, audit)
        else:
            print_phase(5, "Resultado final", "⏭")
            print(f"  ✅ RESULTADO_FINAL.md ya generado")

        # Version control — commit this as v1.0
        try:
            from project_versioning import ProjectVersioning
            pv = ProjectVersioning(self.project_dir)
            if pv.version_count() == 0:
                changes = [
                    f"Proyecto inicial generado: {solution.project_type}",
                    f"Stack: {getattr(solution, 'stack', 'N/A')}",
                    f"Score de auditoría: {self.state.get('audit_score', 0)}/100",
                    f"Security score: {self.state.get('security_score', '?')}/100",
                ]
                if brief and brief.implicit_features:
                    changes.append(f"Funciones implícitas incluidas: {len(brief.implicit_features)}")
                pv.commit_version(
                    score=self.state.get('audit_score', 0),
                    description=f"Versión inicial: {task[:60]}",
                    changes=changes,
                    trigger="initial"
                )
                pv.save_changelog()
                print(f"  📌 v{pv.current_version()} registrada en CHANGELOG.md")
        except Exception as e:
            logger.debug(f"Versioning: {e}")

        # Record in long-term memory
        try:
            from project_memory import ProjectLongTermMemory
            ltm = ProjectLongTermMemory()
            domain = domain_ctx.domain if domain_ctx else task.split()[0].lower()
            errors = [e.get('message','') for e in
                     (self.state.get('test_report', {}) or {}).get('errors_found', [])]
            ltm.record_project_outcome(
                slug=self.state.slug, domain=domain, task=task,
                score=self.state.get('audit_score', 0),
                stack=getattr(solution, 'stack', ''),
                duration_s=int(time.time() - (self.state.get('created_at') or time.time())),
                errors=errors[:5],
                lessons=[]
            )
            if errors:
                ltm.learn_from_errors(domain, errors)
        except Exception as e:
            logger.debug(f"LTM record: {e}")

        # FASE 5.5: Generate client survey
        try:
            from client_survey import generate_survey
            survey_path = generate_survey(task)
            self.state.set("client_survey_path", survey_path)
            print(f"  📋 Encuesta para el cliente generada: {survey_path}")
        except Exception as e:
            logger.debug(f"Survey: {e}")
            survey_path = ""

        # FASE 6: GitHub + CI/CD (optional)
        if not self.state.phase_done(6):
            self.phase6_github(task, solution)

        # FASE 6.5: Generate CI/CD workflows
        if self.state.get("github_url"):
            try:
                from cicd_generator import CICDGenerator
                cicd = CICDGenerator(self.project_dir)
                created = cicd.generate()
                self.state.set("cicd_files", created)
                print(f"  🔄 CI/CD: {len(created)} archivos generados")
            except Exception as e:
                logger.debug(f"CI/CD: {e}")

        # Summary
        score = self.state.get("audit_score", 0)
        tokens = self.state.get("tokens_used", 0)
        github_url = self.state.get("github_url", "")
        test_ok = test_report_dict.get("overall_pass", False)
        survey = self.state.get("client_survey_path", "")

        sep = "=" * 60
        security_score = self.state.get("security_score", "?")
        commercial = self.state.get("commercial_estimate", {})
        commercial_str = commercial.get("project_price_usd", "?") + " USD" if commercial else "?"
        reflexion_ok = "✅" if not self.state.get("reflexion_summary", "").startswith("🔴") else "⚠️"

        # Production readiness verdict
        if score >= 80 and test_ok and (isinstance(security_score, int) and security_score >= 70):
            verdict = "✅ LISTO PARA PRODUCCIÓN"
        elif score >= 60:
            verdict = "⚠️  FUNCIONAL — ajustes recomendados antes de clientes"
        else:
            verdict = "🔴 REQUIERE MEJORAS — score bajo"

        print(f"""
{sep}
{verdict}
{sep}
📁 outputs/{self.state.slug}/
📄 Archivos: RESULTADO_FINAL.md · CODE_REVIEW.md · SECURITY_REPORT.md
📊 Auditoría:  {score}/100
🔒 Seguridad:  {security_score}/100
{reflexion_ok} Code Review
🧪 Tests:      {"✅ Pasaron" if test_ok else "⚠️  Ver test_report.json"}
💰 Valor:      {commercial_str}
📋 Encuesta:   {survey}
🔢 Tokens:     {tokens:,}
{"🔗 GitHub:    " + github_url if github_url else ""}
{sep}

Para mejorar con encuesta del cliente:
  python project_improver.py "{task}" {survey}

Para acceso móvil del cliente a la encuesta:
  python survey_webhook.py --link "{task}"
""")


def main():
    parser = argparse.ArgumentParser(description="Agente Autónomo IA v10.0")
    parser.add_argument("task", nargs="?", default="",
                        help="Descripción del proyecto a construir")
    parser.add_argument("--reset", action="store_true",
                        help="Resetear estado antes de empezar")
    parser.add_argument("--no-interactive", action="store_true",
                        help="No hacer preguntas interactivas")
    args = parser.parse_args()

    task = args.task

    if args.reset and not task:
        from state_manager import StateManager
        StateManager.reset_all()
        print("✅ Todos los estados reseteados")
        return

    if not task:
        try:
            print("¿Qué proyecto quieres construir?")
            print("Ejemplos: 'tienda ropa con pagos', 'sistema reservas médicas', 'landing startup'")
            task = input("\n→ ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nBye!")
            return

    if not task:
        print("❌ Debes especificar un proyecto")
        return

    runner = AgentRunner()
    runner.run(task, reset=args.reset, interactive=not args.no_interactive)


if __name__ == "__main__":
    main()
