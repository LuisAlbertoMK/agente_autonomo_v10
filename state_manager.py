"""
state_manager.py — Estado por tarea en states/nombre.json
Reanuda si se interrumpe · Sin estado compartido entre tareas
"""
import json
import re
import unicodedata
from pathlib import Path
from typing import Optional


def _slugify(text: str) -> str:
    """Convert text to filesystem-safe slug."""
    # Normalize unicode (remove accents)
    text = unicodedata.normalize('NFD', text)
    text = ''.join(c for c in text if unicodedata.category(c) != 'Mn')
    text = text.lower()
    text = re.sub(r'[^a-z0-9\s_-]', '', text)
    text = re.sub(r'[\s_-]+', '_', text).strip('_')
    return text[:60] or "tarea"


class StateManager:
    STATES_DIR = Path(__file__).parent / "states"

    def __init__(self, task: str):
        self.task = task
        self.slug = _slugify(task)
        self.STATES_DIR.mkdir(exist_ok=True)
        self.path = self.STATES_DIR / f"{self.slug}.json"
        self._state = self._load()

    def _load(self) -> dict:
        if self.path.exists():
            try:
                return json.loads(self.path.read_text())
            except json.JSONDecodeError:
                pass
        return {
            "task": self.task,
            "slug": self.slug,
            "current_phase": 0,
            "completed_phases": [],
            "questionnaire": {},
            "solution": {},
            "generated_files": [],
            "audit_score": 0,
            "github_url": "",
            "tokens_used": 0,
            "provider_used": "",
            "created_at": None,
            "updated_at": None,
        }

    def _save(self):
        import time
        now = int(time.time())
        if not self._state.get("created_at"):
            self._state["created_at"] = now
        self._state["updated_at"] = now
        self.path.write_text(json.dumps(self._state, indent=2, ensure_ascii=False))

    # ─── Phase management ───────────────────────────────────────────────
    def phase_done(self, phase: int) -> bool:
        return phase in self._state["completed_phases"]

    def mark_phase_complete(self, phase: int):
        if phase not in self._state["completed_phases"]:
            self._state["completed_phases"].append(phase)
        self._state["current_phase"] = phase + 1
        self._save()

    def get_phase(self) -> int:
        return self._state["current_phase"]

    # ─── Data access ────────────────────────────────────────────────────
    def set(self, key: str, value):
        self._state[key] = value
        self._save()

    def get(self, key: str, default=None):
        return self._state.get(key, default)

    def update(self, data: dict):
        self._state.update(data)
        self._save()

    def add_generated_file(self, filepath: str):
        if filepath not in self._state["generated_files"]:
            self._state["generated_files"].append(filepath)
            self._save()

    def add_tokens(self, n: int, provider: str = ""):
        self._state["tokens_used"] = self._state.get("tokens_used", 0) + n
        if provider:
            self._state["provider_used"] = provider
        self._save()

    def reset(self):
        if self.path.exists():
            self.path.unlink()
        self._state = self._load()

    def to_dict(self) -> dict:
        return dict(self._state)

    # ─── Class methods ──────────────────────────────────────────────────
    @classmethod
    def list_all(cls) -> list:
        cls.STATES_DIR.mkdir(exist_ok=True)
        states = []
        for p in sorted(cls.STATES_DIR.glob("*.json")):
            try:
                data = json.loads(p.read_text())
                states.append(data)
            except Exception:
                pass
        return states

    @classmethod
    def reset_all(cls):
        cls.STATES_DIR.mkdir(exist_ok=True)
        for p in cls.STATES_DIR.glob("*.json"):
            p.unlink()

    @classmethod
    def reset_task(cls, task: str):
        slug = _slugify(task)
        path = cls.STATES_DIR / f"{slug}.json"
        if path.exists():
            path.unlink()
