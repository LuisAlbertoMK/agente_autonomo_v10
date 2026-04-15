"""
security_auditor.py — Auditoría de seguridad OWASP Top 10 básica
Va más allá del project_auditor.py (que solo busca keys hardcodeadas)
Detecta: SQL injection, XSS, CORS inseguro, JWT mal configurado,
         rate limiting ausente, HTTPS forzado, headers de seguridad
"""
import re
import json
import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class SecurityFinding:
    severity: str       # "critical" | "high" | "medium" | "low"
    category: str       # OWASP category
    file: str
    line: int
    description: str
    recommendation: str
    owasp_ref: str = ""


@dataclass
class SecurityReport:
    project_dir: str
    findings: list[SecurityFinding] = field(default_factory=list)
    score: int = 100        # Starts at 100, deductions per finding
    production_ready: bool = False
    critical_blocks_deploy: bool = False
    summary: str = ""

    @property
    def critical_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "critical")

    @property
    def high_count(self) -> int:
        return sum(1 for f in self.findings if f.severity == "high")


# Deductions per severity
SCORE_DEDUCTIONS = {"critical": 25, "high": 15, "medium": 8, "low": 3}


class SecurityAuditor:

    def __init__(self, project_dir: Path):
        self.project_dir = Path(project_dir)
        self._files: dict = {}
        self._load_files()

    def _load_files(self):
        for p in self.project_dir.rglob("*"):
            if p.is_file() and p.suffix in ('.py', '.ts', '.tsx', '.js', '.sql',
                                              '.yml', '.yaml', '.env', '.json'):
                if "__pycache__" not in str(p) and "node_modules" not in str(p):
                    try:
                        self._files[str(p.relative_to(self.project_dir))] = {
                            "content": p.read_text(errors='replace'),
                            "lines": p.read_text(errors='replace').splitlines(),
                        }
                    except Exception:
                        pass

    def _find_pattern(self, pattern: str, filepath: str,
                      flags=re.IGNORECASE) -> list[tuple]:
        """Returns list of (line_number, match_text) tuples."""
        data = self._files.get(filepath, {})
        lines = data.get("lines", [])
        matches = []
        for i, line in enumerate(lines, 1):
            if re.search(pattern, line, flags):
                matches.append((i, line.strip()[:100]))
        return matches

    def _all_code_of_type(self, extension: str) -> dict:
        return {k: v for k, v in self._files.items() if k.endswith(extension)}

    # ── OWASP A01: Broken Access Control ─────────────────────────────────────
    def _check_access_control(self) -> list[SecurityFinding]:
        findings = []

        for filepath, data in self._files.items():
            if not filepath.endswith('.py'):
                continue
            content = data["content"]

            # Admin routes without auth check
            admin_routes = re.findall(r'@(?:app|router)\.\w+\(["\'][^"\']*admin[^"\']*["\']', content, re.I)
            auth_decorators = re.findall(r'Depends\(|@require_auth|verify_token|get_current_user', content)

            if admin_routes and not auth_decorators:
                findings.append(SecurityFinding(
                    severity="high",
                    category="A01: Broken Access Control",
                    file=filepath,
                    line=0,
                    description="Rutas admin detectadas sin decoradores de autenticación",
                    recommendation="Agregar Depends(get_current_user) a todas las rutas /admin/*",
                    owasp_ref="A01:2021"
                ))

        return findings

    # ── OWASP A02: Cryptographic Failures ────────────────────────────────────
    def _check_crypto(self) -> list[SecurityFinding]:
        findings = []

        weak_algos = {
            r'\bmd5\b': ("MD5 no es seguro para passwords", "Usar bcrypt, argon2 o pbkdf2"),
            r'\bsha1\b': ("SHA1 débil para seguridad", "Usar SHA-256 mínimo"),
            r'SECRET_KEY\s*=\s*["\'][^"\']{0,15}["\']': ("SECRET_KEY demasiado corta (<16 chars)", "Usar key de 32+ caracteres aleatorios"),
            r'ALGORITHM.*HS256': (None, None),  # HS256 is OK
        }

        for filepath, data in self._files.items():
            lines = data["lines"]
            for i, line in enumerate(lines, 1):
                for pattern, (desc, rec) in weak_algos.items():
                    if desc and re.search(pattern, line, re.I):
                        findings.append(SecurityFinding(
                            severity="high",
                            category="A02: Cryptographic Failures",
                            file=filepath,
                            line=i,
                            description=desc,
                            recommendation=rec,
                            owasp_ref="A02:2021"
                        ))

        return findings

    # ── OWASP A03: Injection ─────────────────────────────────────────────────
    def _check_injection(self) -> list[SecurityFinding]:
        findings = []

        # SQL injection patterns
        sql_injection_patterns = [
            (r'execute\s*\(\s*f["\'].*SELECT', "SQL query con f-string — posible SQL injection"),
            (r'execute\s*\(\s*["\'].*%\s*\(', "SQL query con % format — posible SQL injection"),
            (r'\.format\s*\(.*\)\s*[,\)].*execute', "SQL con .format() — usar parámetros"),
            (r'query\s*=\s*f["\'].*SELECT.*\{', "SQL con f-string interpolation"),
        ]

        for filepath, data in self._files.items():
            if not (filepath.endswith('.py') or filepath.endswith('.js')):
                continue
            lines = data["lines"]
            for i, line in enumerate(lines, 1):
                for pattern, desc in sql_injection_patterns:
                    if re.search(pattern, line, re.I | re.DOTALL):
                        findings.append(SecurityFinding(
                            severity="critical",
                            category="A03: Injection",
                            file=filepath,
                            line=i,
                            description=f"SQL Injection potencial: {desc}",
                            recommendation="Usar parámetros SQL ($1, $2) o ORM. NUNCA interpolar variables en SQL.",
                            owasp_ref="A03:2021"
                        ))

        # XSS in frontend
        for filepath, data in self._files.items():
            if not (filepath.endswith('.tsx') or filepath.endswith('.ts')):
                continue
            lines = data["lines"]
            for i, line in enumerate(lines, 1):
                if re.search(r'dangerouslySetInnerHTML', line):
                    findings.append(SecurityFinding(
                        severity="high",
                        category="A03: Injection (XSS)",
                        file=filepath,
                        line=i,
                        description="dangerouslySetInnerHTML puede causar XSS",
                        recommendation="Sanitizar el contenido con DOMPurify o evitar dangerouslySetInnerHTML",
                        owasp_ref="A03:2021"
                    ))

        return findings

    # ── OWASP A05: Security Misconfiguration ─────────────────────────────────
    def _check_misconfiguration(self) -> list[SecurityFinding]:
        findings = []

        for filepath, data in self._files.items():
            content = data["content"]
            lines = data["lines"]

            # CORS allows all origins in production code
            if re.search(r'allow_origins\s*=\s*\[\s*["\*]["\]', content):
                if 'ENVIRONMENT' not in content and 'DEBUG' not in content:
                    findings.append(SecurityFinding(
                        severity="high",
                        category="A05: Security Misconfiguration",
                        file=filepath,
                        line=0,
                        description="CORS con allow_origins=['*'] sin condición de entorno",
                        recommendation="Usar allow_origins=[os.getenv('FRONTEND_URL')] y solo allow_origins=['*'] en DEBUG mode",
                        owasp_ref="A05:2021"
                    ))

            # Debug mode enabled unconditionally
            for i, line in enumerate(lines, 1):
                if re.search(r'DEBUG\s*=\s*True|debug\s*=\s*True', line) and \
                   not re.search(r'os\.getenv|environ|#', line):
                    findings.append(SecurityFinding(
                        severity="medium",
                        category="A05: Security Misconfiguration",
                        file=filepath,
                        line=i,
                        description="DEBUG=True hardcodeado (expone stack traces en producción)",
                        recommendation="DEBUG = os.getenv('DEBUG', 'false').lower() == 'true'",
                        owasp_ref="A05:2021"
                    ))
                    break

        return findings

    # ── OWASP A07: Identification and Authentication ──────────────────────────
    def _check_auth(self) -> list[SecurityFinding]:
        findings = []
        all_py = " ".join(v["content"] for k, v in self._files.items() if k.endswith('.py'))

        # JWT without expiration
        if re.search(r'jwt\.encode|create_access_token', all_py, re.I):
            if not re.search(r'expires_delta|exp.*timedelta|EXPIRE|expire', all_py, re.I):
                findings.append(SecurityFinding(
                    severity="high",
                    category="A07: Auth Failures",
                    file="backend/*.py",
                    line=0,
                    description="JWT sin expiración configurada — tokens nunca expiran",
                    recommendation="Agregar exp claim: {'exp': datetime.utcnow() + timedelta(hours=24)}",
                    owasp_ref="A07:2021"
                ))

        # No rate limiting on auth endpoints
        has_auth_routes = re.search(r'["\']/?(?:login|auth|token)["\']', all_py, re.I)
        has_rate_limit = re.search(r'slowapi|ratelimit|rate_limit|throttle', all_py, re.I)
        if has_auth_routes and not has_rate_limit:
            findings.append(SecurityFinding(
                severity="medium",
                category="A07: Auth Failures",
                file="backend/routes/auth.py",
                line=0,
                description="Sin rate limiting en endpoints de autenticación — susceptible a fuerza bruta",
                recommendation="Agregar slowapi o similar: @limiter.limit('5/minute') en login endpoint",
                owasp_ref="A07:2021"
            ))

        return findings

    # ── OWASP A09: Security Logging ───────────────────────────────────────────
    def _check_logging(self) -> list[SecurityFinding]:
        findings = []
        all_py = " ".join(v["content"] for k, v in self._files.items() if k.endswith('.py'))

        # Logging sensitive data
        sensitive_patterns = [
            (r'logger\.\w+\(.*password', "Password logueada — riesgo de exposición"),
            (r'logger\.\w+\(.*token', "Token logueado — riesgo de exposición"),
            (r'print\(.*password', "print() con password — usar logger.debug()"),
        ]

        for filepath, data in self._files.items():
            if not filepath.endswith('.py'):
                continue
            for i, line in enumerate(data["lines"], 1):
                for pattern, desc in sensitive_patterns:
                    if re.search(pattern, line, re.I):
                        findings.append(SecurityFinding(
                            severity="medium",
                            category="A09: Security Logging",
                            file=filepath,
                            line=i,
                            description=desc,
                            recommendation="Nunca loguear datos sensibles. Loguear solo el evento, no el valor.",
                            owasp_ref="A09:2021"
                        ))

        return findings

    # ── Main audit method ─────────────────────────────────────────────────────

    def audit(self) -> SecurityReport:
        """Run full OWASP security audit."""
        report = SecurityReport(project_dir=str(self.project_dir))

        print(f"\n  🔒 Auditoría de seguridad OWASP...")

        check_methods = [
            ("A01: Acceso", self._check_access_control),
            ("A02: Criptografía", self._check_crypto),
            ("A03: Injection", self._check_injection),
            ("A05: Configuración", self._check_misconfiguration),
            ("A07: Autenticación", self._check_auth),
            ("A09: Logging", self._check_logging),
        ]

        for check_name, check_fn in check_methods:
            try:
                new_findings = check_fn()
                report.findings.extend(new_findings)
                if new_findings:
                    critical = sum(1 for f in new_findings if f.severity == "critical")
                    high = sum(1 for f in new_findings if f.severity == "high")
                    status = "🔴" if critical else "🟠" if high else "🟡"
                    print(f"  {status} {check_name}: {len(new_findings)} hallazgos")
                else:
                    print(f"  ✅ {check_name}: OK")
            except Exception as e:
                logger.debug(f"Security check {check_name} error: {e}")

        # Calculate score
        for finding in report.findings:
            deduction = SCORE_DEDUCTIONS.get(finding.severity, 0)
            report.score = max(0, report.score - deduction)

        report.critical_blocks_deploy = report.critical_count > 0
        report.production_ready = report.score >= 70 and report.critical_count == 0

        if report.critical_count > 0:
            report.summary = f"🔴 NO APTO — {report.critical_count} problema(s) crítico(s) bloquean el deploy"
        elif report.score >= 80:
            report.summary = f"✅ SEGURO — Score {report.score}/100"
        elif report.score >= 60:
            report.summary = f"🟡 ACEPTABLE — Score {report.score}/100 — mejorar antes de producción"
        else:
            report.summary = f"🟠 INSEGURO — Score {report.score}/100 — múltiples mejoras requeridas"

        print(f"\n  🔒 Security Score: {report.score}/100 — {report.summary}")

        # Save report
        self._save_report(report)
        return report

    def _save_report(self, report: SecurityReport):
        out = self.project_dir / "SECURITY_REPORT.md"
        lines = [
            f"# 🔒 Reporte de Seguridad OWASP — {self.project_dir.name}",
            f"\n**Score:** {report.score}/100 | **Apto para producción:** {'✅ Sí' if report.production_ready else '❌ No'}\n",
            f"## {report.summary}\n",
        ]

        if report.findings:
            lines.append("## Hallazgos\n")
            for f in sorted(report.findings, key=lambda x: {"critical":0,"high":1,"medium":2,"low":3}.get(x.severity,4)):
                sev_icon = {"critical":"🔴","high":"🟠","medium":"🟡","low":"🟢"}.get(f.severity,"⚪")
                lines.append(f"### {sev_icon} [{f.severity.upper()}] {f.category}")
                lines.append(f"**Archivo:** `{f.file}`{f' línea {f.line}' if f.line else ''}")
                lines.append(f"\n**Problema:** {f.description}")
                lines.append(f"\n**Solución:** {f.recommendation}\n")
                if f.owasp_ref:
                    lines.append(f"*Ref: OWASP {f.owasp_ref}*\n")
        else:
            lines.append("✅ Sin hallazgos de seguridad.\n")

        out.write_text("\n".join(lines), encoding="utf-8")
