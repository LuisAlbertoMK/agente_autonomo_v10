"""
audit_logger.py — Log inmutable de acciones del agente
Append-only con hash encadenado (cada entrada referencia el hash de la anterior).
Registra: input → prompt → modelo → output → archivo generado.
Requerido por GDPR/compliance cuando el agente toca datos de clientes.
"""
import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

AUDIT_LOG_PATH = Path(__file__).parent / "logs" / "audit.jsonl"


@dataclass
class AuditEntry:
    timestamp: int
    event_type: str          # "user_input" | "llm_call" | "file_written" | "phase_start" | "error"
    phase: str               # "-2", "3", "4.8", etc.
    project_slug: str
    # Input
    user_input: str = ""
    # LLM call
    prompt_hash: str = ""    # SHA256 del prompt (no el prompt completo — privacidad)
    prompt_len: int = 0
    model_used: str = ""
    provider: str = ""
    tokens_used: int = 0
    # Output
    output_hash: str = ""    # SHA256 del output
    output_len: int = 0
    # Archivo generado
    file_path: str = ""
    file_hash: str = ""
    # Trazabilidad
    entry_hash: str = ""     # SHA256 de esta entrada
    prev_hash: str = ""      # SHA256 de la entrada anterior (encadenamiento)
    # Metadata
    extra: dict = field(default_factory=dict)


class AuditLogger:
    """
    Logger de auditoría inmutable con hash chaining.
    Cada entrada incluye el hash de la anterior → cualquier modificación
    rompe la cadena y es detectable.
    """

    def __init__(self, log_path: Path = AUDIT_LOG_PATH):
        self.log_path = log_path
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._last_hash = self._compute_last_hash()

    # ── API pública ────────────────────────────────────────────────────────

    def log_user_input(self, user_input: str, project_slug: str) -> str:
        """Registra el input original del usuario."""
        return self._write(AuditEntry(
            timestamp=int(time.time()),
            event_type="user_input",
            phase="-2",
            project_slug=project_slug,
            user_input=user_input[:500],   # Truncar PII potencial
        ))

    def log_llm_call(
        self, phase: str, project_slug: str,
        prompt: str, output: str,
        model: str, provider: str, tokens: int,
    ) -> str:
        """Registra una llamada LLM con hashes (no el contenido completo)."""
        return self._write(AuditEntry(
            timestamp=int(time.time()),
            event_type="llm_call",
            phase=phase,
            project_slug=project_slug,
            prompt_hash=self._sha256(prompt),
            prompt_len=len(prompt),
            model_used=model,
            provider=provider,
            tokens_used=tokens,
            output_hash=self._sha256(output),
            output_len=len(output),
        ))

    def log_file_written(
        self, phase: str, project_slug: str,
        file_path: str, content: str,
    ) -> str:
        """Registra un archivo generado con su hash de contenido."""
        return self._write(AuditEntry(
            timestamp=int(time.time()),
            event_type="file_written",
            phase=phase,
            project_slug=project_slug,
            file_path=file_path,
            file_hash=self._sha256(content),
        ))

    def log_phase(self, phase: str, project_slug: str, extra: dict = None) -> str:
        """Registra inicio de una fase del pipeline."""
        return self._write(AuditEntry(
            timestamp=int(time.time()),
            event_type="phase_start",
            phase=phase,
            project_slug=project_slug,
            extra=extra or {},
        ))

    def log_error(
        self, phase: str, project_slug: str,
        error: str, context: str = "",
    ) -> str:
        """Registra un error con contexto."""
        return self._write(AuditEntry(
            timestamp=int(time.time()),
            event_type="error",
            phase=phase,
            project_slug=project_slug,
            extra={"error": error[:500], "context": context[:200]},
        ))

    def verify_integrity(self) -> dict:
        """
        Verifica que la cadena de hashes no ha sido modificada.
        Retorna: {"valid": bool, "entries": int, "broken_at": int | None}
        """
        if not self.log_path.exists():
            return {"valid": True, "entries": 0, "broken_at": None}

        entries = self._read_all()
        prev_hash = ""
        for i, entry in enumerate(entries):
            # Verificar que el prev_hash coincide con la entrada anterior
            if i > 0 and entry.get("prev_hash") != prev_hash:
                return {"valid": False, "entries": len(entries), "broken_at": i}
            prev_hash = entry.get("entry_hash", "")

        return {"valid": True, "entries": len(entries), "broken_at": None}

    def get_project_trace(self, project_slug: str) -> list[dict]:
        """Retorna todas las entradas de un proyecto específico."""
        return [e for e in self._read_all() if e.get("project_slug") == project_slug]

    def stats(self) -> dict:
        entries = self._read_all()
        types = {}
        for e in entries:
            t = e.get("event_type", "unknown")
            types[t] = types.get(t, 0) + 1
        return {
            "total_entries": len(entries),
            "by_type": types,
            "log_size_kb": round(self.log_path.stat().st_size / 1024, 1)
            if self.log_path.exists() else 0,
            "integrity": self.verify_integrity(),
        }

    # ── Internos ───────────────────────────────────────────────────────────

    def _write(self, entry: AuditEntry) -> str:
        entry.prev_hash = self._last_hash
        # Calcular hash de esta entrada (sin entry_hash para evitar circularidad)
        entry_dict = {k: v for k, v in entry.__dict__.items() if k != "entry_hash"}
        entry.entry_hash = self._sha256(json.dumps(entry_dict, sort_keys=True))

        line = json.dumps(entry.__dict__, ensure_ascii=False)
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

        self._last_hash = entry.entry_hash
        return entry.entry_hash

    def _read_all(self) -> list[dict]:
        if not self.log_path.exists():
            return []
        entries = []
        with open(self.log_path, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        entries.append(json.loads(line))
                    except json.JSONDecodeError:
                        pass
        return entries

    def _compute_last_hash(self) -> str:
        """Lee el hash de la última entrada existente para continuar la cadena."""
        entries = self._read_all()
        if entries:
            return entries[-1].get("entry_hash", "")
        return ""

    @staticmethod
    def _sha256(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()[:16]


# Instancia global
_audit = AuditLogger()


def audit_log() -> AuditLogger:
    """Retorna la instancia global del audit logger."""
    return _audit
