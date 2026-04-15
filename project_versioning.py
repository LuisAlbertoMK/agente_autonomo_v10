"""
project_versioning.py — Control de versiones entre iteraciones del proyecto
v1 → v2 → v3 con changelog legible (negocio, no solo git diff)
"""
import re
import json
import time
import logging
import subprocess
from pathlib import Path
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class ProjectVersion:
    version: str               # "1.0", "1.1", "2.0"
    date: str
    score: int
    description: str           # Business-level description of changes
    changes: list              # List of change descriptions
    git_commit: str = ""
    trigger: str = ""          # "initial" | "client_survey" | "error_fix" | "manual"


class ProjectVersioning:
    def __init__(self, project_dir: Path):
        self.project_dir = Path(project_dir)
        self.versions_file = self.project_dir / ".versions.json"
        self.versions = self._load()

    def _load(self) -> list:
        if self.versions_file.exists():
            try:
                return json.loads(self.versions_file.read_text())
            except Exception:
                pass
        return []

    def _save(self):
        self.versions_file.write_text(
            json.dumps(self.versions, indent=2, ensure_ascii=False)
        )

    def _git(self, *args) -> tuple:
        try:
            r = subprocess.run(
                ["git"] + list(args),
                cwd=str(self.project_dir),
                capture_output=True, text=True, timeout=30
            )
            return r.returncode == 0, r.stdout.strip()
        except Exception:
            return False, ""

    def _ensure_git(self):
        if not (self.project_dir / ".git").exists():
            self._git("init", "-b", "main")
            self._git("config", "user.email", "agent@autonomo.ia")
            self._git("config", "user.name", "Agente Autónomo IA v8")

    def _next_version(self, trigger: str) -> str:
        if not self.versions:
            return "1.0"
        last = self.versions[-1]["version"]
        major, minor = last.split(".")
        if trigger == "client_survey":
            return f"{int(major)+1}.0"   # Major bump for client-driven changes
        return f"{major}.{int(minor)+1}"  # Minor bump for fixes/improvements

    def commit_version(self, score: int, description: str,
                       changes: list, trigger: str = "initial") -> ProjectVersion:
        """Create a git commit and record a business-readable version."""
        self._ensure_git()

        version_str = self._next_version(trigger)

        # Stage all changes
        self._git("add", "-A")
        commit_msg = f"v{version_str}: {description[:60]}"
        ok, _ = self._git("commit", "-m", commit_msg)

        # Get commit hash
        _, commit_hash = self._git("rev-parse", "--short", "HEAD")

        version = ProjectVersion(
            version=version_str,
            date=time.strftime("%Y-%m-%d %H:%M"),
            score=score,
            description=description,
            changes=changes,
            git_commit=commit_hash,
            trigger=trigger,
        )
        self.versions.append(version.__dict__)
        self._save()

        logger.info(f"Version {version_str} committed: {commit_hash}")
        return version

    def diff_summary(self, from_version: str = None, to_version: str = None) -> str:
        """Return business-readable diff between versions."""
        if len(self.versions) < 2:
            return "Primera versión — sin historial previo"

        v_from = self.versions[-2] if not from_version else next(
            (v for v in self.versions if v["version"] == from_version), self.versions[-2]
        )
        v_to = self.versions[-1] if not to_version else next(
            (v for v in self.versions if v["version"] == to_version), self.versions[-1]
        )

        lines = [
            f"## Cambios v{v_from['version']} → v{v_to['version']}\n",
            f"**Fecha:** {v_to['date']}",
            f"**Score:** {v_from['score']}/100 → {v_to['score']}/100",
            f"**Trigger:** {v_to.get('trigger', 'manual')}\n",
            f"### Qué cambió:\n" + "\n".join(f"- {c}" for c in v_to.get("changes", [])),
        ]
        return "\n".join(lines)

    def changelog_md(self) -> str:
        """Generate full CHANGELOG.md content."""
        if not self.versions:
            return "# Changelog\n\nSin versiones aún."

        lines = [f"# Changelog — {self.project_dir.name}\n"]
        for v in reversed(self.versions):
            trigger_icon = {"initial": "🚀", "client_survey": "📋",
                           "error_fix": "🐛", "manual": "✏️"}.get(v.get("trigger", ""), "📌")
            lines.append(f"## {trigger_icon} v{v['version']} — {v['date']}")
            lines.append(f"**Score:** {v['score']}/100 | "
                        f"**Commit:** `{v.get('git_commit', '?')}`")
            lines.append(f"\n{v.get('description', '')}\n")
            if v.get("changes"):
                for change in v["changes"]:
                    lines.append(f"- {change}")
            lines.append("")

        return "\n".join(lines)

    def save_changelog(self):
        """Write CHANGELOG.md to project directory."""
        changelog_path = self.project_dir / "CHANGELOG.md"
        changelog_path.write_text(self.changelog_md(), encoding="utf-8")

    def current_version(self) -> str:
        return self.versions[-1]["version"] if self.versions else "0.0"

    def version_count(self) -> int:
        return len(self.versions)
