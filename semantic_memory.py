"""
semantic_memory.py — Memoria semántica con embeddings locales
Usa sentence-transformers (CPU, ~80MB) para búsqueda por significado.
FTS5 de memory.py se mantiene como fallback rápido si no hay modelo.
Sin API externa. Sin costo. Offline.

Ejemplo de mejora:
  FTS5 busca: "JWT error" → no encuentra "fallo al validar token"
  Semántico:  "JWT error" → encuentra "fallo al validar token" (similitud: 0.91)
"""
import json
import logging
import sqlite3
import time
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

DB_PATH = Path(__file__).parent / "semantic_memory.db"
MODEL_NAME = "all-MiniLM-L6-v2"   # 80MB, corre en CPU, muy rápido


class SemanticMemory:
    """
    Memoria con búsqueda semántica por similitud coseno.
    Guarda embeddings junto al contenido. Compatible con memory.py.
    """

    def __init__(self):
        self._model = None
        self._model_available = False
        self._init_db()
        self._load_model()

    # ── Setup ──────────────────────────────────────────────────────────────

    def _load_model(self) -> None:
        try:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(MODEL_NAME)
            self._model_available = True
            logger.info(f"[SEMANTIC] Modelo '{MODEL_NAME}' cargado — búsqueda semántica activa")
        except ImportError:
            logger.info(
                "[SEMANTIC] sentence-transformers no instalado. "
                "Instala con: pip install sentence-transformers --break-system-packages\n"
                "Usando FTS5 como fallback."
            )
        except Exception as e:
            logger.warning(f"[SEMANTIC] No se pudo cargar modelo: {e} — usando FTS5")

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS semantic_entries (
                    id         INTEGER PRIMARY KEY AUTOINCREMENT,
                    kind       TEXT NOT NULL,
                    title      TEXT NOT NULL,
                    content    TEXT NOT NULL,
                    tags       TEXT DEFAULT '[]',
                    embedding  BLOB,           -- numpy array serializado
                    score      REAL DEFAULT 0.0,
                    created    INTEGER DEFAULT (strftime('%s','now')),
                    used       INTEGER DEFAULT 0
                );
                PRAGMA journal_mode=WAL;
                PRAGMA busy_timeout=5000;
            """)

    def _connect(self):
        conn = sqlite3.connect(str(DB_PATH), timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    # ── Escritura ──────────────────────────────────────────────────────────

    def remember(self, kind: str, title: str, content: str,
                 tags: list = None, score: float = 0.0) -> int:
        """Guarda una memoria con su embedding."""
        embedding_blob = None
        if self._model_available:
            try:
                import numpy as np
                text_to_embed = f"{title}. {content[:500]}"
                embedding = self._model.encode(text_to_embed, normalize_embeddings=True)
                embedding_blob = embedding.astype("float32").tobytes()
            except Exception as e:
                logger.debug(f"[SEMANTIC] Error generando embedding: {e}")

        tags_json = json.dumps(tags or [])
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO semantic_entries(kind, title, content, tags, embedding, score) "
                "VALUES (?,?,?,?,?,?)",
                (kind, title, content, tags_json, embedding_blob, score)
            )
            return cursor.lastrowid

    # ── Búsqueda ───────────────────────────────────────────────────────────

    def search(self, query: str, limit: int = 5,
               kind: Optional[str] = None,
               min_similarity: float = 0.35) -> list[dict]:
        """
        Busca por similitud semántica si hay modelo. Fallback a LIKE si no.
        Retorna lista de dicts con campo 'similarity' (0-1).
        """
        if self._model_available:
            return self._semantic_search(query, limit, kind, min_similarity)
        return self._text_search(query, limit, kind)

    def _semantic_search(self, query: str, limit: int,
                         kind: Optional[str], min_sim: float) -> list[dict]:
        import numpy as np

        try:
            query_emb = self._model.encode(query, normalize_embeddings=True).astype("float32")
        except Exception as e:
            logger.warning(f"[SEMANTIC] Error en encode: {e}")
            return self._text_search(query, limit, kind)

        with self._connect() as conn:
            sql = "SELECT * FROM semantic_entries WHERE embedding IS NOT NULL"
            params = []
            if kind:
                sql += " AND kind = ?"
                params.append(kind)
            rows = conn.execute(sql, params).fetchall()

        results = []
        for row in rows:
            try:
                stored = np.frombuffer(row["embedding"], dtype="float32")
                # Similitud coseno (ambos normalizados → producto punto)
                sim = float(np.dot(query_emb, stored))
                if sim >= min_sim:
                    results.append({**dict(row), "similarity": round(sim, 3),
                                    "tags": json.loads(row["tags"] or "[]")})
            except Exception:
                continue

        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:limit]

    def _text_search(self, query: str, limit: int, kind: Optional[str]) -> list[dict]:
        """Fallback: búsqueda LIKE básica cuando no hay modelo."""
        with self._connect() as conn:
            sql = ("SELECT *, 0.5 as similarity FROM semantic_entries "
                   "WHERE (title LIKE ? OR content LIKE ?)")
            params = [f"%{query}%", f"%{query}%"]
            if kind:
                sql += " AND kind = ?"
                params.append(kind)
            sql += f" ORDER BY score DESC LIMIT {limit}"
            rows = conn.execute(sql, params).fetchall()
        return [{**dict(r), "tags": json.loads(r["tags"] or "[]")} for r in rows]

    # ── Utilidades ─────────────────────────────────────────────────────────

    def get_context_for_file(self, filepath: str, project_type: str = "") -> str:
        """Retorna contexto semántico relevante para un archivo específico."""
        query = f"{filepath} {project_type}"
        results = self.search(query, limit=3, min_similarity=0.4)
        if not results:
            return ""
        lines = [f"# Memoria semántica relevante para {filepath}:"]
        for r in results:
            lines.append(f"- [{r['kind']}] {r['title']} (sim: {r['similarity']})")
            lines.append(f"  {r['content'][:200]}")
        return "\n".join(lines)

    def stats(self) -> dict:
        with self._connect() as conn:
            total = conn.execute("SELECT COUNT(*) FROM semantic_entries").fetchone()[0]
            with_emb = conn.execute(
                "SELECT COUNT(*) FROM semantic_entries WHERE embedding IS NOT NULL"
            ).fetchone()[0]
        return {
            "total": total,
            "with_embeddings": with_emb,
            "model_active": self._model_available,
            "model_name": MODEL_NAME if self._model_available else "none (FTS fallback)",
        }

    def migrate_from_memory(self, memory_db_path: Path = None) -> int:
        """
        Importa memorias existentes de memory.py y genera embeddings.
        Útil para migración inicial.
        """
        src = memory_db_path or (Path(__file__).parent / "agent_memory.db")
        if not src.exists():
            return 0

        src_conn = sqlite3.connect(str(src))
        src_conn.row_factory = sqlite3.Row
        rows = src_conn.execute("SELECT * FROM memories").fetchall()
        src_conn.close()

        migrated = 0
        for row in rows:
            self.remember(
                kind=row["kind"],
                title=row["title"],
                content=row["content"],
                tags=json.loads(row["tags"] or "[]"),
                score=row["score"],
            )
            migrated += 1

        logger.info(f"[SEMANTIC] Migradas {migrated} memorias desde memory.db")
        return migrated


# Instancia global lazy
_instance: Optional[SemanticMemory] = None


def get_semantic_memory() -> SemanticMemory:
    global _instance
    if _instance is None:
        _instance = SemanticMemory()
    return _instance
