"""
project_memory.py — Memoria de largo plazo entre proyectos
Aprende patrones de dominios: "veterinarias siempre necesitan WhatsApp para recordatorios"
Diferente de memory.py (errores técnicos) y client_memory.py (contexto de cliente)
Este aprende PATRONES DE DOMINIO acumulados entre todos los proyectos
"""
import json
import time
import sqlite3
import logging
from pathlib import Path
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent / "project_long_term_memory.db"


@dataclass
class DomainPattern:
    domain: str                           # "veterinaria", "ciber", "restaurante"
    pattern_type: str                     # "always_needed", "often_needed", "mistake", "tip"
    description: str                      # What was learned
    evidence_count: int = 1              # How many projects confirmed this
    confidence: float = 0.5             # 0-1
    examples: list = field(default_factory=list)  # Project slugs that confirmed this
    created_at: int = field(default_factory=lambda: int(time.time()))
    last_seen: int = field(default_factory=lambda: int(time.time()))


class ProjectLongTermMemory:
    """
    Learns across ALL projects over time.
    After 3+ projects of same domain → high confidence patterns emerge.
    """

    def __init__(self):
        self._init_db()
        self._preload_domain_knowledge()

    def _connect(self):
        conn = sqlite3.connect(str(DB_PATH), timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS domain_patterns (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    domain       TEXT NOT NULL,
                    pattern_type TEXT NOT NULL,
                    description  TEXT NOT NULL,
                    evidence     INTEGER DEFAULT 1,
                    confidence   REAL DEFAULT 0.5,
                    examples     TEXT DEFAULT '[]',
                    created_at   INTEGER,
                    last_seen    INTEGER
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS project_outcomes (
                    id          INTEGER PRIMARY KEY AUTOINCREMENT,
                    slug        TEXT NOT NULL,
                    domain      TEXT NOT NULL,
                    task        TEXT NOT NULL,
                    score       INTEGER DEFAULT 0,
                    stack       TEXT DEFAULT '',
                    duration_s  INTEGER DEFAULT 0,
                    errors      TEXT DEFAULT '[]',
                    lessons     TEXT DEFAULT '[]',
                    created_at  INTEGER DEFAULT (strftime('%s','now'))
                )
            """)

    def _preload_domain_knowledge(self):
        """Seed with known patterns from software engineering experience."""
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM domain_patterns").fetchone()[0]
            if count > 0:
                return

        known_patterns = [
            # Ciber café
            ("ciber", "always_needed", "Control de tiempo por PC con contador visual en pantalla"),
            ("ciber", "always_needed", "Cobro por hora con fracciones de 15/30 minutos"),
            ("ciber", "always_needed", "Control de impresiones con costo por página (B/N y color)"),
            ("ciber", "always_needed", "Caja con apertura/cierre de turno y reporte del día"),
            ("ciber", "often_needed", "Venta de snacks y bebidas integrada a la caja"),
            ("ciber", "often_needed", "Bloqueo remoto de PC desde el panel del operador"),
            ("ciber", "tip", "Los clientes de ciber café son principalmente jóvenes — UI simple y visual"),
            ("ciber", "tip", "Necesitan reportes por turno para cuadrar caja, no solo diario"),
            # Veterinaria
            ("veterinaria", "always_needed", "Historial médico por mascota con vacunas, consultas, medicamentos"),
            ("veterinaria", "always_needed", "Agenda de citas con recordatorio automático (WhatsApp o SMS)"),
            ("veterinaria", "often_needed", "Inventario de medicamentos con alertas de stock bajo"),
            ("veterinaria", "often_needed", "Facturación con datos fiscales del dueño"),
            ("veterinaria", "tip", "Los datos médicos de mascotas son sensibles — cumplir con privacidad"),
            ("veterinaria", "tip", "El veterinario necesita ver historial completo en menos de 3 clics"),
            # Restaurante
            ("restaurante", "always_needed", "Sistema de comandas desde mesa con QR o tablet"),
            ("restaurante", "always_needed", "Estado de cocina en tiempo real por pedido"),
            ("restaurante", "always_needed", "Caja con propinas y división de cuenta"),
            ("restaurante", "often_needed", "Delivery con tracking y WhatsApp al cliente"),
            ("restaurante", "tip", "El mesero usa celular — diseño mobile-first obligatorio"),
            # Gimnasio
            ("gimnasio", "always_needed", "Control de membresías con fecha de vencimiento y alertas"),
            ("gimnasio", "always_needed", "Registro de asistencia por huella o código"),
            ("gimnasio", "often_needed", "Rutinas de ejercicio personalizadas por entrenador"),
            ("gimnasio", "tip", "Los pagos son recurrentes — el sistema debe manejar renovaciones"),
            # General e-commerce
            ("tienda", "always_needed", "Catálogo con categorías, búsqueda y filtros"),
            ("tienda", "always_needed", "Carrito persistente que no se pierde al cerrar el browser"),
            ("tienda", "always_needed", "Panel de admin para gestión de productos e inventario"),
            ("tienda", "often_needed", "Integración con WhatsApp para notificar pedidos"),
            ("tienda", "tip", "El inventario debe actualizarse en tiempo real para evitar ventas de stock 0"),
        ]

        for domain, ptype, desc in known_patterns:
            with self._connect() as conn:
                conn.execute("""
                    INSERT INTO domain_patterns(domain, pattern_type, description, evidence, confidence, examples, created_at, last_seen)
                    VALUES(?,?,?,2,0.8,'[]',?,?)
                """, (domain, ptype, desc, int(time.time()), int(time.time())))

    def get_patterns_for_domain(self, domain: str, min_confidence: float = 0.5) -> list[DomainPattern]:
        """Get learned patterns for a domain."""
        # Try exact match first, then fuzzy
        with self._connect() as conn:
            rows = conn.execute("""
                SELECT * FROM domain_patterns
                WHERE (domain = ? OR ? LIKE '%' || domain || '%' OR domain LIKE '%' || ? || '%')
                  AND confidence >= ?
                ORDER BY confidence DESC, evidence DESC
                LIMIT 20
            """, (domain, domain, domain, min_confidence)).fetchall()

        patterns = []
        for r in rows:
            try:
                examples = json.loads(r["examples"] or "[]")
            except Exception:
                examples = []
            patterns.append(DomainPattern(
                domain=r["domain"],
                pattern_type=r["pattern_type"],
                description=r["description"],
                evidence_count=r["evidence"],
                confidence=r["confidence"],
                examples=examples,
            ))
        return patterns

    def context_for_generation(self, domain: str, project_type: str = "") -> str:
        """Returns context string to inject when generating code for a domain."""
        patterns = self.get_patterns_for_domain(domain)
        if not patterns:
            return ""

        always = [p for p in patterns if p.pattern_type == "always_needed"]
        often = [p for p in patterns if p.pattern_type == "often_needed"]
        tips = [p for p in patterns if p.pattern_type == "tip"]

        lines = [f"\n# PATRONES APRENDIDOS PARA DOMINIO '{domain.upper()}':"]
        if always:
            lines.append("## SIEMPRE necesario en este tipo de negocio:")
            for p in always:
                lines.append(f"  ✅ {p.description} (confianza: {p.confidence:.0%})")
        if often:
            lines.append("## FRECUENTEMENTE necesario:")
            for p in often:
                lines.append(f"  📋 {p.description}")
        if tips:
            lines.append("## TIPS del dominio:")
            for p in tips:
                lines.append(f"  💡 {p.description}")

        return "\n".join(lines)

    def record_project_outcome(self, slug: str, domain: str, task: str,
                                score: int, stack: str, duration_s: int,
                                errors: list, lessons: list):
        """Record what happened in a project for future learning."""
        with self._connect() as conn:
            conn.execute("""
                INSERT INTO project_outcomes(slug, domain, task, score, stack, duration_s, errors, lessons)
                VALUES(?,?,?,?,?,?,?,?)
            """, (slug, domain, task, score, stack, duration_s,
                  json.dumps(errors), json.dumps(lessons)))

        # Update confidence of confirmed patterns
        if score >= 70:
            self._reinforce_patterns(domain, slug)

    def _reinforce_patterns(self, domain: str, project_slug: str):
        """Increase confidence of patterns confirmed by a successful project."""
        with self._connect() as conn:
            patterns = conn.execute(
                "SELECT id, examples, evidence, confidence FROM domain_patterns WHERE domain=?",
                (domain,)
            ).fetchall()
            for p in patterns:
                examples = json.loads(p["examples"] or "[]")
                if project_slug not in examples:
                    examples.append(project_slug)
                new_conf = min(0.99, p["confidence"] + 0.05)
                conn.execute("""
                    UPDATE domain_patterns
                    SET evidence=evidence+1, confidence=?, examples=?, last_seen=?
                    WHERE id=?
                """, (new_conf, json.dumps(examples), int(time.time()), p["id"]))

    def add_pattern(self, domain: str, pattern_type: str, description: str,
                    confidence: float = 0.6):
        """Manually add a learned pattern."""
        with self._connect() as conn:
            # Check if similar pattern exists
            existing = conn.execute(
                "SELECT id FROM domain_patterns WHERE domain=? AND description LIKE ?",
                (domain, f"%{description[:30]}%")
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE domain_patterns SET evidence=evidence+1 WHERE id=?",
                    (existing["id"],)
                )
            else:
                conn.execute("""
                    INSERT INTO domain_patterns(domain, pattern_type, description, confidence, created_at, last_seen)
                    VALUES(?,?,?,?,?,?)
                """, (domain, pattern_type, description, confidence,
                      int(time.time()), int(time.time())))
        logger.info(f"Pattern added: [{domain}] {description[:60]}")

    def stats(self) -> dict:
        with self._connect() as conn:
            domains = conn.execute(
                "SELECT domain, COUNT(*) as n FROM domain_patterns GROUP BY domain"
            ).fetchall()
            projects = conn.execute(
                "SELECT COUNT(*), AVG(score) FROM project_outcomes"
            ).fetchone()
            return {
                "domains_learned": {r["domain"]: r["n"] for r in domains},
                "total_projects": projects[0] or 0,
                "avg_score": round(projects[1] or 0, 1),
            }

    def learn_from_errors(self, domain: str, errors: list):
        """Extract patterns from errors to avoid them in future projects."""
        for error in errors[:5]:
            if "ModuleNotFoundError" in error or "ImportError" in error:
                mod = re.search(r"'([^']+)'", error)
                if mod:
                    self.add_pattern(
                        domain, "mistake",
                        f"Módulo '{mod.group(1)}' debe estar en requirements.txt para proyectos de {domain}",
                        confidence=0.9
                    )


import re
