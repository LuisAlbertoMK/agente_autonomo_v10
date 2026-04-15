"""
client_memory.py — Memoria de contexto de cliente
Diferente de memory.py (que guarda errores técnicos)
Guarda: nombre del cliente, su negocio, historial de proyectos,
preferencias, decisiones importantes, contexto que no debe perderse
"""
import json
import time
import sqlite3
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

DB_PATH = Path(__file__).parent / "client_memory.db"


@dataclass
class ClientProfile:
    client_id: str           # slug del nombre del cliente
    name: str
    business_type: str = ""
    business_description: str = ""
    tech_preferences: list = field(default_factory=list)
    constraints: list = field(default_factory=list)   # "usa Windows", "no tiene Docker", etc
    projects: list = field(default_factory=list)      # historial de proyectos
    notes: list = field(default_factory=list)         # notas importantes
    last_contact: int = field(default_factory=lambda: int(time.time()))

    def to_context_string(self) -> str:
        lines = [
            f"CLIENTE: {self.name}",
            f"NEGOCIO: {self.business_type} — {self.business_description}",
        ]
        if self.tech_preferences:
            lines.append(f"PREFERENCIAS TÉCNICAS: {', '.join(self.tech_preferences)}")
        if self.constraints:
            lines.append(f"RESTRICCIONES CONOCIDAS: {', '.join(self.constraints)}")
        if self.projects:
            lines.append(f"PROYECTOS PREVIOS: {len(self.projects)}")
            for p in self.projects[-3:]:  # Last 3
                lines.append(f"  - {p.get('name', '?')} ({p.get('date', '?')}) Score: {p.get('score', '?')}")
        if self.notes:
            lines.append(f"NOTAS IMPORTANTES:")
            for n in self.notes[-5:]:
                lines.append(f"  • {n}")
        return "\n".join(lines)


class ClientMemory:
    def __init__(self):
        self._init_db()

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
                CREATE TABLE IF NOT EXISTS clients (
                    client_id  TEXT PRIMARY KEY,
                    name       TEXT NOT NULL,
                    data       TEXT DEFAULT '{}',
                    created    INTEGER DEFAULT (strftime('%s','now')),
                    updated    INTEGER DEFAULT (strftime('%s','now'))
                )
            """)

    def save_client(self, profile: ClientProfile):
        with self._connect() as conn:
            data = json.dumps(profile.__dict__, ensure_ascii=False)
            conn.execute("""
                INSERT INTO clients(client_id, name, data, updated)
                VALUES(?, ?, ?, strftime('%s','now'))
                ON CONFLICT(client_id) DO UPDATE SET
                    name=excluded.name, data=excluded.data,
                    updated=strftime('%s','now')
            """, (profile.client_id, profile.name, data))

    def get_client(self, client_id: str) -> Optional[ClientProfile]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT data FROM clients WHERE client_id=?", (client_id,)
            ).fetchone()
        if not row:
            return None
        try:
            data = json.loads(row["data"])
            return ClientProfile(**data)
        except Exception:
            return None

    def get_or_create(self, client_id: str, name: str = "") -> ClientProfile:
        existing = self.get_client(client_id)
        if existing:
            return existing
        profile = ClientProfile(client_id=client_id, name=name or client_id)
        self.save_client(profile)
        return profile

    def add_project(self, client_id: str, project_name: str,
                    score: int = 0, notes: str = ""):
        profile = self.get_or_create(client_id)
        profile.projects.append({
            "name": project_name,
            "date": time.strftime("%Y-%m-%d"),
            "score": score,
            "notes": notes,
        })
        profile.last_contact = int(time.time())
        self.save_client(profile)

    def add_note(self, client_id: str, note: str):
        profile = self.get_or_create(client_id)
        profile.notes.append(f"[{time.strftime('%Y-%m-%d')}] {note}")
        self.save_client(profile)

    def add_constraint(self, client_id: str, constraint: str):
        profile = self.get_or_create(client_id)
        if constraint not in profile.constraints:
            profile.constraints.append(constraint)
        self.save_client(profile)

    def list_clients(self) -> list:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT client_id, name, updated FROM clients ORDER BY updated DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def context_for_task(self, client_id: str) -> str:
        """Returns context string to inject into LLM calls."""
        profile = self.get_client(client_id)
        if not profile:
            return ""
        return f"\n# CONTEXTO DEL CLIENTE:\n{profile.to_context_string()}\n"

    def stats(self) -> dict:
        clients = self.list_clients()
        return {"total_clients": len(clients), "clients": clients[:10]}
