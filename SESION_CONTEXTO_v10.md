# 📦 Sesión Contexto — Agente Autónomo IA v10
> Contexto mínimo para retomar · Marzo 2026
> **52 módulos · 48/48 tests ✅ · $0/mes en APIs · v10.1 hotfix**

---

## ¿Qué es?

Ingeniero autónomo: input vago → proyecto completo (código + tests + OWASP + CI/CD + valor comercial).

---

## Flujo — 19 fases

```
-2  prompt_optimizer   → brief + sanitización injection + audit_log   ← v10
-1  research_agent     → SearXNG + Tavily + DDG
 0  platform_manager   → Failover + circuit breaker                    ← v10
 1  questionnaire      → Enriquecido con brief
 2  architecture       → Stack + aprobación USD
 3  code_generator     → context_builder + import_validator pre-write  ← v10
3.5 dependency_inst    → pip + pnpm + docker
 4  project_auditor    → 10 criterios + auto-fix
4.5 test_runner        → Docker + HTTP + pytest
4.6 error_solver       → Karpathy 100 intentos
4.7 reflexion          → LLM review + USD
4.8 security_auditor   → OWASP 6 categorías
4.9 e2e_runner         → httpx simulado
[5] drift_detector     → brief vs proyecto semántico                   ← v10
 5  resultado final    → Veredicto PRODUCCIÓN
5.7 versioning         → CHANGELOG.md auto + LTM
 6  github_publisher   → Push GitHub
6.5 cicd_generator     → GitHub Actions por stack
```

---

## Historial bugs + peticiones — completo

| v | Bug / Petición | Solución | Archivo |
|---|----------------|----------|---------|
| 3 | Slugs acentos/comas | `_slugify()` unicode | `state_manager.py` |
| 3 | Estado heredado | Reset inicio sesión | `state_manager.py` |
| 3 | tokens=0 crash | Guard clause | `karpathy_loop_real.py` |
| 3 | Karpathy falso | subprocess + timeout | `karpathy_loop_real.py` |
| 4-5 | Optional imports crash | try/except 12 módulos | múltiples |
| 4-5 | Ecommerce no detectado | Regex expandido | `prompt_optimizer.py` |
| 4-5 | Dashboard sin Ollama | Fallback graceful | `dashboard.py` |
| 6-7 | Multi-tenant mezclaba datos | Template por tenant_id | `multitenant_generator.py` |
| 6-7 | IDE falso positivo | RAM<2GB **Y** CPU>65% | `ide_detector.py` |
| 6-7 | optimizer mataba OS | Whitelist procesos | `system_optimizer.py` |
| 8 | OWASP sin categorías | 6 categorías reales | `security_auditor.py` |
| 8 | reflexion sin USD | Estimator integrado | `reflexion.py` |
| 8 | E2E sin usuario real | httpx vs Selenium | `e2e_runner.py` |
| 8 | CI/CD genérico | Lee stack generado | `cicd_generator.py` |
| 9 | cost_estimator pm=None | Guard PlatformManager() | `cost_estimator.py` |
| 9 | Input vago incoherente | Phase -2 brief | `prompt_optimizer.py` |
| 9 | Sin memoria cross-proyectos | LTM SQLite dominio | `project_memory.py` |
| 9 | user_id distinto entre archivos | Coherencia cross-archivo | `context_builder.py` |
| 9 | Sin versioning cliente | CHANGELOG.md auto | `project_versioning.py` |
| 9 | Tokens sin aprobación | Aprobación previa | `cost_estimator.py` |
| **10** | Injection vía web | Sanitizar + `<external_data>` | `prompt_injection_guard.py` |
| **10** | API keys texto plano | OS keyring + vault XOR | `secrets_vault.py` |
| **10** | JSON LLM sin validar | Pydantic v2 + retry x3 | `llm_output_validator.py` |
| **10** | SQLite lock paralelo | WAL + busy_timeout=5000 | `memory.py` + 2 |
| **10** | Provider loop de errores | Circuit breaker OPEN/CLOSED | `platform_manager.py` |
| **10** | FTS5 sin semántica | sentence-transformers local | `semantic_memory.py` |
| **10** | Karpathy se auto-evaluaba | Ground truth externo 5 golden | `eval_harness.py` |
| **10** | Sin trazabilidad LLM calls | Log inmutable hash-chained | `audit_logger.py` |
| **10** | LLM alucina imports | AST parse pre-escritura | `import_validator.py` |
| **10** | Dashboard expuesto | Middleware 30 req/min IP | `dashboard.py` |
| **10** | Ctrl+C perdía progreso | SIGINT handler + checkpoint | `agent_runner.py` |
| **10** | Sin observabilidad externa | `/health` + `/metrics` Prometheus | `dashboard.py` |
| **10** | Proyecto ≠ brief cliente | Drift semántico fase 5 | `drift_detector.py` |
| **10.1** | SyntaxError: string literal sin cerrar en signal handler | Reemplazar newline crudo por `\n` en print() | `agent_runner.py:67` |
| **10.1** | SyntaxError: f-string sin cerrar en drift detector | Reemplazar newline crudo por `\n` en f-string | `agent_runner.py:740` |
| **10.1** | SyntaxError: PlainTextResponse con newline crudo + comillas anidadas en f-string | `"\n".join()` + comillas simples en `stats.get('total',0)` | `dashboard.py:1546-1558` |
| **10.1** | NameError: `estimate_cost` no importada | `from solution_engine import estimate_cost` antes de uso | `agent_runner.py:238` |
| **10.1** | NameError: `remaining` usado antes de definirse | Mover cálculo de `remaining` antes de `use_parallel` | `agent_runner.py:330-343` |
| **10.1** | NameError: `args` fuera de scope en método | Usar parámetro `interactive` ya disponible en `run()` | `agent_runner.py:248` |
| **10.1** | Circuit breaker nunca reseteaba tras éxito | Agregar `_cb_record_success(provider)` tras call exitoso | `platform_manager.py:142` |
| **10.1** | Versión incorrecta en dashboard (v3.0/v5) | Actualizar a v10.0 en título, header y terminal | `dashboard.py` |
| **10.1** | `/metrics` 500 por `psutil` no instalado | `pip install psutil` + ya en requirements.txt | `dashboard.py` |
| **10.1** | JS SyntaxError: `\n` en Python `"""` = newline real en JS strings | Escapar como `\\n` en clearTerminal, runCmd, confirm() (5 líneas) | `dashboard.py:811,818,821,967,974` |
| **10.1** | JS SyntaxError: renderQuickCmds comillas rotas en onclick | Usar `&quot;` HTML entities en lugar de escapar comillas | `dashboard.py:802` |
| **10.1** | Sin plantillas base por tipo de proyecto | Nuevo skill `seeds/project-seeds.md` + auto-inject en `skill_loader.py` | `skills/seeds/`, `skill_loader.py` |
| **10.2** | NameError: `Optional` no importada | `from typing import Optional` en imports | `agent_runner.py:13` |
| **10.2** | NameError: `interactive` fuera de scope en `phase2_solution` | Agregar `interactive` como parámetro del método | `agent_runner.py:204` |
| **10.2** | `domain_ctx` nunca llegaba a `phase3_generate` (siempre None) | Agregar `domain_ctx` como parámetro + pasar desde `run()` | `agent_runner.py:285,319,634` |
| **10.2** | `input()` en phase2 no respetaba modo no-interactivo | Condicionar con `interactive and sys.stdin.isatty()` | `agent_runner.py:269` |
| **10.2** | Import duplicado `from typing import Optional` al final del archivo | Eliminar duplicado en línea 902 | `agent_runner.py` |
| **10.3** | Ollama modelo hardcodeado no instalado | Auto-detectar modelos disponibles vía `/api/tags` | `platform_manager.py:98-127` |
| **10.3** | Questionnaire no usaba brief para enriquecimiento | Pasar `brief` a `run_from_task()` + keywords MANAGEMENT_KEYWORDS | `questionnaire.py:75-155` |
| **10.3** | Solo "Landing Page" generado, no "Sistema de Gestión" | Agregar stack `sistema_gestion` + detection en `determine_solution()` | `solution_engine.py:128-285` |
| **10.3** | Code generation silenciosamente fallaba (0 tokens) | Retry x3 con backoff + error tracking `_failed_files` | `code_generator.py:114-141` |
| **10.3** | Phase 3 marcaba completo con 0 archivos | Guard: si `generated_count==0` → NO marcar completo + abortar | `agent_runner.py:376-395` |
| **10.3** | Cloud providers 403/429 bloqueaban Ollama vía cooldown | Ollama NUNCA skipped por CB/cooldown + reset_cooldowns() en phase3 | `platform_manager.py:163-170,217-227` |
| **10.3** | NameError: `os` no importado en `_start_ide_monitor` | `import os` en imports | `agent_runner.py:5` |
| **10.3** | Ollama timeout 120s insuficiente para 7B en CPU | Aumentar a 300s + CB_RECOVERY_SECS a 600s | `platform_manager.py:34,404` |
| **10.3** | IDE pause bloqueaba agent durante generación | Agregar `AGENT_NO_PAUSE` env var + skip monitor si está set | `agent_runner.py:97-99` |

---

## Decisiones — NO reabrir

| Decisión | Razón |
|----------|-------|
| pnpm no npm | 87% menos disco |
| SearXNG+Tavily+DDG | Brave cobra |
| Sin DSPy | $20-50/compilación |
| No credenciales Google al agente | Riesgo $82K+ |
| IDE: RAM<2GB **Y** CPU>65% | OR = falsos positivos |
| httpx sobre Selenium | Sin setup manual |
| XOR+base64 vault (no AES) | keyring preferido; AES requiere cryptography lib |
| sentence-transformers local | Sin API, sin costo, CPU |
| FTS5 como fallback semántico | Siempre funciona sin deps |

---

## .env mínimo

```bash
GROQ_API_KEY=gsk_...
GEMINI_API_KEY=AIzaSy...
SEARXNG_URL=http://localhost:7777
TAVILY_API_KEY=tvly-...
ANTHROPIC_API_KEY=sk-ant-...   # opcional
OLLAMA_URL=http://localhost:11434
GITHUB_TOKEN=ghp_...
```

---

## Deuda técnica — roadmap v11

| Item | Impacto | Complejidad |
|------|---------|-------------|
| Playwright headless | UI verificada en browser | Alta |
| RAG sobre codebase | Lee todos los archivos | Alta |
| Fine-tuning historial | Aprendizaje real | Muy alta |
| AES-256 real en vault | Reemplazar XOR | Baja |
| Proyectos golden reales | Generar y guardar 5 base | Media |

---

## Comandos

```bash
python -m unittest tests/test_agent.py       # 48/48 OK
python agent_runner.py "descripción"         # flujo completo
python dashboard.py                          # localhost:8080
python secrets_vault.py migrate              # cifrar .env
python secrets_vault.py status              # ver secretos
python karpathy_loop_real.py --overnight     # loop autónomo
curl localhost:8080/health                   # health check
curl localhost:8080/metrics                  # Prometheus
```

---

## Para retomar

1. Sube `SESION_CONTEXTO_v10.md` + `DOCUMENTACION_COMPLETA_v10.md`
2. Di: **"Retoma v10, necesito [X]"**

*v10.1 · Marzo 2026 · 52 módulos · 48/48 tests · 13 mejoras v10 + 10 hotfixes v10.1 · Seeds skill activo*
