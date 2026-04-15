"""
project_auditor.py — Auditoría 10 criterios (0-100) + auto-fix si score < 60
Criterios C1-C10 · Peso ponderado · Correcciones automáticas disponibles
"""
import re
import json
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class CriterionResult:
    id: str
    name: str
    weight: float
    score: int
    status: str  # CUMPLE | PARCIAL | NO_CUMPLE
    evidence: list = field(default_factory=list)
    gaps: list = field(default_factory=list)
    fix_available: bool = False


CRITERIA_CONFIG = [
    ("C1",  "Estructura del proyecto",      10),
    ("C2",  "Gestión de dependencias",       10),
    ("C3",  "Variables de entorno",          10),
    ("C4",  "Manejo de errores y reintentos",12),
    ("C5",  "Logging estructurado",           8),
    ("C6",  "Patrones de agente IA",         20),
    ("C7",  "Seguridad",                     15),
    ("C8",  "Tipado y calidad de código",     8),
    ("C9",  "Testing",                        7),
    ("C10", "Documentación",                 10),
]


class ProjectAuditor:
    def __init__(self, project_dir: Path):
        self.project_dir = Path(project_dir)
        self._files: dict = {}  # path → content
        self._load_files()

    def _load_files(self):
        for p in self.project_dir.rglob("*"):
            if p.is_file() and p.suffix in ('.py', '.ts', '.tsx', '.js', '.sql',
                                              '.md', '.json', '.yml', '.yaml',
                                              '.txt', '.env'):
                try:
                    self._files[str(p.relative_to(self.project_dir))] = p.read_text(errors='replace')
                except Exception:
                    pass

    def _all_code(self) -> str:
        return "\n".join(self._files.values())

    def _py_files(self) -> dict:
        return {k: v for k, v in self._files.items() if k.endswith('.py')}

    # ─── Individual criteria ─────────────────────────────────────────────────

    def _c1_structure(self) -> CriterionResult:
        ev, gaps = [], []
        score = 0
        files = set(self._files.keys())

        if any('main.py' in f or 'app.py' in f for f in files):
            ev.append("Entry point (main.py/app.py) presente")
            score += 25
        if any('requirements' in f for f in files):
            ev.append("requirements.txt presente")
            score += 20
        if any('docker' in f.lower() for f in files):
            ev.append("Dockerfile presente")
            score += 20
        if any('src/' in f or 'app/' in f or 'routes/' in f for f in files):
            ev.append("Estructura de directorios organizada")
            score += 20
        if any('readme' in f.lower() for f in files):
            ev.append("README presente")
            score += 15

        if score < 50:
            gaps.append("Falta estructura básica del proyecto")
        if not any('routes/' in f or 'views/' in f for f in files):
            gaps.append("Sin separación de rutas/controladores")
        if not any('models' in f for f in files):
            gaps.append("Sin capa de modelos separada")

        return CriterionResult("C1", "Estructura del proyecto", 10, min(score, 100),
                               _status(score), ev, gaps, False)

    def _c2_dependencies(self) -> CriterionResult:
        ev, gaps = [], []
        score = 0

        req_file = next((f for f in self._files if 'requirements' in f.lower()), None)
        if req_file:
            ev.append("requirements.txt presente")
            score += 30
            content = self._files[req_file]
            pinned = sum(1 for line in content.splitlines()
                        if '==' in line and not line.startswith('#'))
            if pinned > 3:
                ev.append(f"{pinned} dependencias con versión fija")
                score += 40
            else:
                gaps.append("Versiones sin fijar (usar ==x.y.z)")
        else:
            gaps.append("Sin requirements.txt o package.json")

        if any('package.json' in f for f in self._files):
            ev.append("package.json presente")
            score = min(score + 30, 100)

        return CriterionResult("C2", "Gestión de dependencias", 10, min(score, 100),
                               _status(score), ev, gaps, True)

    def _c3_env_vars(self) -> CriterionResult:
        ev, gaps = [], []
        score = 0
        code = self._all_code()

        if any('.env' in f for f in self._files):
            ev.append(".env o .env.example presente")
            score += 30
        else:
            gaps.append("Sin .env.example")

        if any('.gitignore' in f for f in self._files):
            ev.append(".gitignore presente")
            score += 20
        else:
            gaps.append("Sin .gitignore (secrets pueden commitearse)")

        uses_env = bool(re.search(r'os\.getenv|os\.environ|process\.env|Settings|BaseSettings', code))
        if uses_env:
            ev.append("Uso de variables de entorno detectado")
            score += 50
        else:
            gaps.append("El código NO usa os.getenv() o equivalente")

        return CriterionResult("C3", "Variables de entorno", 10, min(score, 100),
                               _status(score), ev, gaps, True)

    def _c4_error_handling(self) -> CriterionResult:
        ev, gaps = [], []
        score = 0
        code = self._all_code()

        try_count = code.count('try:')
        except_count = code.count('except')
        if try_count >= 3:
            ev.append(f"{try_count} bloques try/except")
            score += 30
        elif try_count > 0:
            ev.append(f"{try_count} bloques try/except (insuficientes)")
            score += 15
        else:
            gaps.append("Cero bloques try/except en código crítico")

        if re.search(r'retry|tenacity|backoff|@retry', code):
            ev.append("Lógica de retry presente")
            score += 35
        else:
            gaps.append("Sin lógica de retry para llamadas externas")

        if re.search(r'timeout=|Timeout|TIMEOUT', code):
            ev.append("Timeouts definidos")
            score += 20
        else:
            gaps.append("Sin timeouts definidos en llamadas HTTP")

        if re.search(r'raise|HTTPException|raise_for_status', code):
            ev.append("Excepciones se propagan correctamente")
            score += 15

        return CriterionResult("C4", "Manejo de errores y reintentos", 12, min(score, 100),
                               _status(score), ev, gaps, True)

    def _c5_logging(self) -> CriterionResult:
        ev, gaps = [], []
        score = 0
        code = self._all_code()

        if re.search(r'import logging|getLogger|logging\.basicConfig', code):
            ev.append("Módulo logging configurado")
            score += 60
            if re.search(r'logger\.info|logger\.error|logger\.warning|logger\.debug', code):
                ev.append("Logger con niveles usado correctamente")
                score += 30
            if re.search(r'%(asctime)s|format=.*level', code):
                ev.append("Formato estructurado configurado")
                score += 10
        elif re.search(r'print\(', code):
            ev.append("print() statements presentes (sin niveles)")
            score += 10
            gaps.append("Solo usa print() en lugar de logging")
        else:
            gaps.append("Sin logging de ningún tipo")

        return CriterionResult("C5", "Logging estructurado", 8, min(score, 100),
                               _status(score), ev, gaps, True)

    def _c6_ai_patterns(self) -> CriterionResult:
        ev, gaps = [], []
        score = 0
        code = self._all_code()

        if re.search(r'messages\s*=\s*\[|conversation|chat_history|history', code):
            ev.append("Historial de conversación presente")
            score += 20

        if re.search(r'system\s*=|system_prompt|SYSTEM_PROMPT|role.*system', code):
            ev.append("System prompt definido")
            score += 20
        else:
            gaps.append("Sin system prompt definido")

        if re.search(r'max_tokens|MAX_TOKENS|context.*window|trim.*messages|sliding.*window', code):
            ev.append("Gestión de context window")
            score += 20
        else:
            gaps.append("Sin gestión de context window (historial puede crecer ilimitado)")

        if re.search(r'tool_use|tools\s*=|function_call|@tool', code):
            ev.append("Tool use / function calling presente")
            score += 20

        if re.search(r'prompts/|\.txt.*prompt|PROMPT.*=\s*["\']', code):
            ev.append("Prompts externalizados")
            score += 10
        else:
            gaps.append("Prompts hardcodeados en el código")

        if re.search(r'model\s*=\s*os\.getenv|MODEL.*env|configurable.*model', code, re.IGNORECASE):
            ev.append("Modelo configurable via entorno")
            score += 10

        return CriterionResult("C6", "Patrones de agente IA", 20, min(score, 100),
                               _status(score), ev, gaps, True)

    def _c7_security(self) -> CriterionResult:
        ev, gaps = [], []
        score = 100

        code = self._all_code()
        has_hardcoded = False

        # Check for hardcoded secrets
        patterns = [
            (r'api_key\s*=\s*["\'][a-zA-Z0-9\-_]{20,}', "API key hardcodeada"),
            (r'password\s*=\s*["\'][^"\']{4,}', "Password hardcodeada"),
            (r'secret\s*=\s*["\'][^"\']{8,}', "Secret hardcodeado"),
            (r'sk-[a-zA-Z0-9]{20,}', "OpenAI API key expuesta"),
            (r'sk-ant-[a-zA-Z0-9]{20,}', "Anthropic API key expuesta"),
            (r'gsk_[a-zA-Z0-9]{20,}', "Groq API key expuesta"),
        ]

        for pattern, msg in patterns:
            if re.search(pattern, code):
                gaps.append(f"⚠️⚠️ {msg} en el código")
                score -= 40
                has_hardcoded = True

        if not has_hardcoded:
            ev.append("Sin credenciales hardcodeadas detectadas")

        if any('.gitignore' in f for f in self._files):
            gitignore = self._files.get('.gitignore', '')
            if '.env' in gitignore:
                ev.append(".env está en .gitignore")
            else:
                gaps.append(".env NO está en .gitignore")
                score -= 20

        if re.search(r'HTTPSConnection|verify=True|ssl_context|HTTPS', code):
            ev.append("Conexiones HTTPS verificadas")
        elif re.search(r'verify=False|ssl._create_unverified', code):
            gaps.append("SSL verification deshabilitada")
            score -= 15

        if re.search(r'parameterized|bind|execute\(.*%s|execute\(.*\?', code):
            ev.append("Queries parametrizadas (protección SQL injection)")
            score += 10

        return CriterionResult("C7", "Seguridad", 15, max(0, min(score, 100)),
                               _status(max(0, min(score, 100))), ev, gaps, True)

    def _c8_typing(self) -> CriterionResult:
        ev, gaps = [], []
        score = 0
        py_files = self._py_files()

        if not py_files:
            return CriterionResult("C8", "Tipado y calidad de código", 8, 50,
                                   "PARCIAL", ["No hay archivos Python"], [], False)

        total_funcs = 0
        typed_funcs = 0
        has_docs = 0

        for content in py_files.values():
            funcs = re.findall(r'def \w+\(([^)]*)\)(\s*->[^:]+)?:', content)
            total_funcs += len(funcs)
            for params, ret in funcs:
                if ':' in params or ret.strip():
                    typed_funcs += 1
            if '"""' in content or "'''" in content:
                has_docs += 1

        if total_funcs > 0:
            ratio = typed_funcs / total_funcs
            score += int(ratio * 60)
            if ratio > 0.7:
                ev.append(f"{typed_funcs}/{total_funcs} funciones con type hints")
            else:
                gaps.append(f"Solo {typed_funcs}/{total_funcs} funciones tienen type hints")

        if has_docs > 0:
            ev.append(f"Docstrings en {has_docs} módulos")
            score += 30
        else:
            gaps.append("Sin docstrings en módulos")

        # Check function length
        long_funcs = sum(1 for c in py_files.values()
                        for _ in re.finditer(r'def \w+', c)
                        if c.count('\n') > 50)
        if long_funcs == 0:
            ev.append("Funciones de tamaño razonable")
            score += 10

        return CriterionResult("C8", "Tipado y calidad de código", 8, min(score, 100),
                               _status(score), ev, gaps, True)

    def _c9_testing(self) -> CriterionResult:
        ev, gaps = [], []
        score = 0

        test_files = [f for f in self._files if 'test' in f.lower()]
        if test_files:
            ev.append(f"{len(test_files)} archivos de test encontrados")
            score += 50

            total_tests = sum(
                len(re.findall(r'def test_', self._files[f]))
                for f in test_files
            )
            if total_tests > 0:
                ev.append(f"{total_tests} test functions")
                score += min(total_tests * 5, 40)

            if any('mock' in self._files.get(f, '').lower() or 'patch' in self._files.get(f, '').lower()
                   for f in test_files):
                ev.append("Mocks utilizados en tests")
                score += 10
        else:
            gaps.append("Sin directorio tests/")
            gaps.append("Sin archivos de test")

        return CriterionResult("C9", "Testing", 7, min(score, 100),
                               _status(score), ev, gaps, True)

    def _c10_documentation(self) -> CriterionResult:
        ev, gaps = [], []
        score = 0

        has_readme = any('readme' in f.lower() for f in self._files)
        if has_readme:
            readme = next((v for k, v in self._files.items() if 'readme' in k.lower()), "")
            ev.append("README.md presente")
            score += 30
            if len(readme) > 500:
                ev.append("README con contenido sustancial")
                score += 20
            if '## ' in readme or '# ' in readme:
                ev.append("README estructurado con secciones")
                score += 10
        else:
            gaps.append("Sin README.md")

        has_env_example = any('.env.example' in f for f in self._files)
        if has_env_example:
            ev.append(".env.example documentando variables")
            score += 25
        else:
            gaps.append("Sin .env.example")

        # API docs (FastAPI generates automatically)
        code = self._all_code()
        if re.search(r'FastAPI|description=|summary=|tags=', code):
            ev.append("API con documentación automática (FastAPI)")
            score += 15

        return CriterionResult("C10", "Documentación", 10, min(score, 100),
                               _status(score), ev, gaps, True)

    # ─── Main audit method ───────────────────────────────────────────────────

    def audit(self) -> dict:
        """Run full audit. Returns structured result dict."""
        logger.info(f"🔍 Auditando: {self.project_dir}")

        criteria_fns = [
            self._c1_structure, self._c2_dependencies, self._c3_env_vars,
            self._c4_error_handling, self._c5_logging, self._c6_ai_patterns,
            self._c7_security, self._c8_typing, self._c9_testing,
            self._c10_documentation,
        ]

        results = [fn() for fn in criteria_fns]

        # Weighted score
        total = sum(r.score * r.weight / 100 for r in results)

        if total >= 80:
            status = "CUMPLE"
        elif total >= 60:
            status = "PARCIAL"
        else:
            status = "NO_CUMPLE"

        logger.info(f"📊 Score: {total:.0f}/100 — {status}")

        return {
            "project_name": self.project_dir.name,
            "project_path": str(self.project_dir),
            "total_score": round(total),
            "status": status,
            "criteria": [
                {
                    "id": r.id,
                    "name": r.name,
                    "weight": r.weight,
                    "score": r.score,
                    "status": r.status,
                    "evidence": r.evidence,
                    "gaps": r.gaps,
                    "fix_available": r.fix_available,
                }
                for r in results
            ],
            "files_analyzed": list(self._files.keys()),
            "changes_applied": [],
        }

    def auto_fix(self, audit_result: dict) -> list:
        """Apply automatic fixes for fixable criteria."""
        fixes_applied = []

        # C3 — Create .gitignore
        if not any('.gitignore' in f for f in self._files):
            gitignore = self.project_dir / ".gitignore"
            gitignore.write_text(
                "# Environment\n.env\n*.env\n\n"
                "# Python\n__pycache__/\n*.pyc\n*.pyo\n.venv/\nvenv/\n\n"
                "# Node\nnode_modules/\n.next/\ndist/\n\n"
                "# Editor\n.vscode/\n.idea/\n*.swp\n\n"
                "# Logs\nlogs/\n*.log\n\n"
                "# DB\n*.db\n*.sqlite\n"
            )
            fixes_applied.append("Creado .gitignore")

        # C3 — Create .env.example
        if not any('.env.example' in f for f in self._files):
            env_example = self.project_dir / ".env.example"
            env_example.write_text(
                "# API Keys — Copiar a .env y completar\n"
                "ANTHROPIC_API_KEY=sk-ant-...\n"
                "OPENAI_API_KEY=sk-proj-...\n"
                "GROQ_API_KEY=gsk_...\n"
                "GEMINI_API_KEY=AIza...\n\n"
                "# Base de datos\n"
                "DATABASE_URL=postgresql://user:pass@localhost:5432/dbname\n\n"
                "# App\n"
                "SECRET_KEY=cambiar-en-produccion\n"
                "ENVIRONMENT=development\n"
                "PORT=8000\n"
            )
            fixes_applied.append("Creado .env.example")

        # C7 — Remove hardcoded secrets (replace with env var reference)
        for filepath, content in list(self._files.items()):
            new_content = content
            changed = False
            for pattern, var_name in [
                (r'(api_key\s*=\s*)["\'][a-zA-Z0-9\-_]{20,}["\']',
                 r'\1os.getenv("API_KEY", "")'),
                (r'(sk-[a-zA-Z0-9]{20,})',
                 'os.getenv("OPENAI_API_KEY", "")'),
                (r'(sk-ant-[a-zA-Z0-9\-_]{20,})',
                 'os.getenv("ANTHROPIC_API_KEY", "")'),
                (r'(gsk_[a-zA-Z0-9]{20,})',
                 'os.getenv("GROQ_API_KEY", "")'),
            ]:
                new, n = re.subn(pattern, var_name, new_content)
                if n > 0:
                    new_content = new
                    changed = True

            if changed:
                full_path = self.project_dir / filepath
                if full_path.exists():
                    full_path.write_text(new_content)
                    fixes_applied.append(f"Removidas credenciales hardcodeadas en {filepath}")

        # C10 — Enrich README if too short
        readme_path = next(
            (self.project_dir / f for f in self._files if 'readme' in f.lower()),
            self.project_dir / "README.md"
        )
        if not readme_path.exists() or readme_path.stat().st_size < 200:
            readme_path.write_text(
                f"# {self.project_dir.name}\n\n"
                "Proyecto generado por Agente Autónomo IA v3.0\n\n"
                "## Instalación\n\n```bash\ncp .env.example .env\n"
                "# Completar .env con tus API keys\ndocker-compose up -d\n```\n\n"
                "## Variables de entorno\n\nVer `.env.example`\n\n"
                "## Tests\n\n```bash\npython -m pytest tests/ -v\n```\n"
            )
            fixes_applied.append("README.md creado/enriquecido")

        return fixes_applied


def _status(score: int) -> str:
    if score >= 70:
        return "CUMPLE"
    elif score >= 40:
        return "PARCIAL"
    return "NO_CUMPLE"
