"""
memory.py — SQLite + FTS5 memory system
0.5ms/query · Sin servidor · Persistente entre sesiones
"""
import sqlite3
import json
import time
from pathlib import Path
from typing import Optional


class AgentMemory:
    DB_PATH = Path(__file__).parent / "agent_memory.db"

    def __init__(self):
        self._init_db()
        self._preload_if_empty()

    def _connect(self):
        conn = sqlite3.connect(str(self.DB_PATH), timeout=10)
        conn.row_factory = sqlite3.Row
        # WAL mode: permite lecturas concurrentes sin bloquear escrituras
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _init_db(self):
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS memories (
                    id       INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind     TEXT NOT NULL,
                    title    TEXT NOT NULL,
                    content  TEXT NOT NULL,
                    tags     TEXT DEFAULT '[]',
                    score    REAL DEFAULT 0.0,
                    created  INTEGER DEFAULT (strftime('%s','now')),
                    used     INTEGER DEFAULT 0
                );
                CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts
                USING fts5(title, content, tags, content='memories', content_rowid='id');
                CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
                    INSERT INTO memories_fts(rowid, title, content, tags)
                    VALUES (new.id, new.title, new.content, new.tags);
                END;
                CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
                    INSERT INTO memories_fts(memories_fts, rowid, title, content, tags)
                    VALUES ('delete', old.id, old.title, old.content, old.tags);
                    INSERT INTO memories_fts(rowid, title, content, tags)
                    VALUES (new.id, new.title, new.content, new.tags);
                END;
            """)

    def remember(self, kind: str, title: str, content: str,
                 tags: list = None, score: float = 0.0) -> int:
        tags_json = json.dumps(tags or [])
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO memories(kind, title, content, tags, score) VALUES (?,?,?,?,?)",
                (kind, title, content, tags_json, score)
            )
            return cursor.lastrowid

    def search(self, query: str, kind: str = None, limit: int = 5) -> list:
        with self._connect() as conn:
            if kind:
                rows = conn.execute("""
                    SELECT m.* FROM memories m
                    JOIN memories_fts f ON m.id = f.rowid
                    WHERE memories_fts MATCH ? AND m.kind = ?
                    ORDER BY rank LIMIT ?
                """, (query, kind, limit)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT m.* FROM memories m
                    JOIN memories_fts f ON m.id = f.rowid
                    WHERE memories_fts MATCH ?
                    ORDER BY rank LIMIT ?
                """, (query, limit)).fetchall()

            # Mark as used
            if rows:
                ids = [r['id'] for r in rows]
                conn.execute(
                    f"UPDATE memories SET used = used + 1 WHERE id IN ({','.join('?'*len(ids))})",
                    ids
                )
            return [dict(r) for r in rows]

    def get_context_for_file(self, filename: str, project_type: str = "") -> str:
        """Returns relevant memory context for a given file type."""
        keywords = []
        name = filename.lower()
        if "auth" in name:
            keywords.append("JWT authentication")
        if "payment" in name or "pago" in name or "mercado" in name:
            keywords.append("MercadoPago webhook payment")
        if "cors" in name or "main.py" in name:
            keywords.append("FastAPI CORS")
        if "database" in name or "schema" in name:
            keywords.append("PostgreSQL unique violation")
        if project_type:
            keywords.append(project_type)

        if not keywords:
            return ""

        results = []
        for kw in keywords[:2]:
            hits = self.search(kw, kind="error", limit=2)
            results.extend(hits)

        if not results:
            return ""

        parts = ["# Errores conocidos a evitar:"]
        seen = set()
        for r in results:
            if r['id'] not in seen:
                seen.add(r['id'])
                parts.append(f"## {r['title']}\n{r['content']}\n")
        return "\n".join(parts)

    def all(self, kind: str = None, limit: int = 100) -> list:
        with self._connect() as conn:
            if kind:
                rows = conn.execute(
                    "SELECT * FROM memories WHERE kind=? ORDER BY created DESC LIMIT ?",
                    (kind, limit)).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM memories ORDER BY created DESC LIMIT ?",
                    (limit,)).fetchall()
            return [dict(r) for r in rows]

    def update_score(self, memory_id: int, score: float):
        with self._connect() as conn:
            conn.execute("UPDATE memories SET score=? WHERE id=?", (score, memory_id))

    def stats(self) -> dict:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            by_kind = conn.execute(
                "SELECT kind, COUNT(*) as n FROM memories GROUP BY kind"
            ).fetchall()
            return {"total": total, "by_kind": {r[0]: r[1] for r in by_kind}}

    def _preload_if_empty(self):
        with self._connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
            if count > 0:
                return

        seeds = [
            ("error", "Supabase RLS bloquea queries del backend",
             "Supabase RLS activo bloquea todas las queries del backend a menos que uses service_role key. "
             "Solución: usar SUPABASE_SERVICE_ROLE_KEY en el backend, nunca la anon key para escrituras.",
             ["supabase", "rls", "postgresql"]),
            ("error", "FastAPI CORS rechaza peticiones del frontend",
             "FastAPI por defecto no permite CORS. Solución: agregar CORSMiddleware en main.py:\n"
             "app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_methods=['*'], allow_headers=['*'])",
             ["fastapi", "cors", "frontend"]),
            ("error", "JWT expirado causa 401 en todas las rutas",
             "JWT expira y el frontend no renueva el token automáticamente. "
             "Solución: agregar refresh token endpoint y lógica en el frontend para detectar 401 y renovar.",
             ["jwt", "auth", "401"]),
            ("error", "MercadoPago webhook no llega en desarrollo local",
             "Los webhooks de MercadoPago necesitan una URL pública. "
             "Solución: usar ngrok o cloudflared tunnel para exponer localhost durante desarrollo.",
             ["mercadopago", "webhook", "local"]),
            ("error", "PostgreSQL unique violation en order_items",
             "INSERT sin verificar existencia previa genera unique constraint violation. "
             "Solución: usar INSERT ... ON CONFLICT DO UPDATE SET o verificar con SELECT primero.",
             ["postgresql", "unique", "insert"]),
            ("error", "OSRM timeout causa fallo en route_optimizer",
             "OSRM público puede timeout en horarios de alta carga. "
             "Solución: implementar fallback a Haversine cuando OSRM no responde en <3s.",
             ["osrm", "routing", "timeout"]),
            ("pattern", "Retry con backoff exponencial para llamadas API",
             "Siempre usar tenacity para reintentos:\n"
             "from tenacity import retry, stop_after_attempt, wait_exponential\n"
             "@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))",
             ["retry", "api", "tenacity"]),
            ("pattern", "Variables de entorno con validación en startup",
             "Validar todas las env vars al inicio con Pydantic BaseSettings:\n"
             "class Settings(BaseSettings):\n    api_key: str\n    model_config = SettingsConfigDict(env_file='.env')",
             ["env", "pydantic", "config"]),
            ("skill_tip", "Next.js 15 app router — Server Components por defecto",
             "En Next.js 15, todos los componentes son Server Components por defecto. "
             "Agregar 'use client' solo cuando necesites estado o efectos del browser.",
             ["nextjs", "react", "frontend"]),
            ("skill_tip", "Docker multi-stage build reduce imagen a 1/3",
             "Usar multi-stage build en Dockerfile:\n"
             "FROM python:3.12-slim AS builder\n# instalar deps\nFROM python:3.12-slim\n# copiar solo lo necesario",
             ["docker", "build", "optimization"]),
            ("error", "API key hardcodeada — error de seguridad crítico",
             "Nunca hardcodear API keys en el código. "
             "Solución: usar os.getenv('API_KEY') y agregar .env al .gitignore.",
             ["security", "api_key", "env"]),
            ("error", "Historial de conversación crece sin límite — context overflow",
             "El historial de mensajes puede exceder el context window del modelo. "
             "Solución: mantener solo los últimos N mensajes o usar sliding window con resumen.",
             ["context", "memory", "overflow"]),
            ("pattern", "Logging estructurado con timestamps y niveles",
             "Configurar logging desde el inicio:\n"
             "import logging\nlogging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')\n"
             "logger = logging.getLogger(__name__)",
             ["logging", "debug", "monitoring"]),
        ]

        for kind, title, content, tags in seeds:
            self.remember(kind, title, content, tags)
