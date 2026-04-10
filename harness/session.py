"""
Session: append-only SQLite event log + artifact store.

Each harness run has a unique session_id. The session directory holds:
  - events.db     — SQLite append-only log of every role invocation, tool call,
                    and sprint result
  - spec.md       — Planner handoff artifact
  - eval.md       — most-recent Evaluator handoff artifact
  - memory.md     — bounded cross-sprint memory (Evaluator-written, max 60 lines)

The Session class is the only thing that touches disk. harness.py never reads
or writes files directly — it only calls Session methods.
"""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from harness.artifacts import EvalArtifact, SpecArtifact

SESSIONS_ROOT = Path.home() / ".harness" / "sessions"
MEMORY_MAX_LINES = 60


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Session:
    def __init__(self, session_id: str, directory: Path):
        self.session_id = session_id
        self.directory = directory
        self._db_path = directory / "events.db"
        self._conn: Optional[sqlite3.Connection] = None

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    @classmethod
    def create(cls, task: str, sessions_root: Optional[Path] = None) -> "Session":
        """Create a brand-new session for *task*."""
        root = Path(sessions_root) if sessions_root else SESSIONS_ROOT
        session_id = str(uuid.uuid4())[:8]
        directory = root / session_id
        directory.mkdir(parents=True, exist_ok=True)

        session = cls(session_id=session_id, directory=directory)
        session._ensure_db()
        session.append("session_start", {"task": task})
        return session

    @classmethod
    def resume(cls, session_id: str, sessions_root: Optional[Path] = None) -> "Session":
        """Resume an existing session by id."""
        root = Path(sessions_root) if sessions_root else SESSIONS_ROOT
        directory = root / session_id
        if not directory.exists():
            raise FileNotFoundError(
                f"Session '{session_id}' not found at {directory}"
            )
        session = cls(session_id=session_id, directory=directory)
        session._ensure_db()
        return session

    @classmethod
    def list_sessions(cls, sessions_root: Optional[Path] = None) -> List[dict]:
        """Return metadata for all existing sessions, newest first."""
        root = Path(sessions_root) if sessions_root else SESSIONS_ROOT
        results = []
        if not root.exists():
            return results
        for d in sorted(root.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not d.is_dir():
                continue
            db = d / "events.db"
            if not db.exists():
                continue
            try:
                conn = sqlite3.connect(str(db))
                row = conn.execute(
                    "SELECT data FROM events WHERE event_type='session_start' LIMIT 1"
                ).fetchone()
                conn.close()
                task = json.loads(row[0]).get("task", "") if row else ""
            except Exception:
                task = ""
            results.append({"session_id": d.name, "task": task, "path": str(d)})
        return results

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None

    # ------------------------------------------------------------------
    # Event log
    # ------------------------------------------------------------------

    def _ensure_db(self) -> None:
        if self._conn is None:
            self._conn = sqlite3.connect(str(self._db_path))
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS events (
                    id      INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts      TEXT    NOT NULL,
                    event_type TEXT NOT NULL,
                    data    TEXT    NOT NULL
                )"""
            )
            self._conn.commit()

    def append(self, event_type: str, data: dict) -> None:
        """Append an event to the log."""
        self._ensure_db()
        self._conn.execute(
            "INSERT INTO events (ts, event_type, data) VALUES (?, ?, ?)",
            (_now(), event_type, json.dumps(data)),
        )
        self._conn.commit()

    def get_events(self, event_type: Optional[str] = None) -> List[dict]:
        """Return all events, optionally filtered by event_type."""
        self._ensure_db()
        if event_type:
            rows = self._conn.execute(
                "SELECT id, ts, event_type, data FROM events WHERE event_type=? ORDER BY id",
                (event_type,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT id, ts, event_type, data FROM events ORDER BY id"
            ).fetchall()
        return [
            {"id": r[0], "ts": r[1], "event_type": r[2], "data": json.loads(r[3])}
            for r in rows
        ]

    def sprint_count(self) -> int:
        """Return the number of completed generator sprints so far."""
        events = self.get_events("sprint_complete")
        return len(events)

    # ------------------------------------------------------------------
    # Artifacts (spec.md, eval.md, memory.md)
    # ------------------------------------------------------------------

    def _artifact_path(self, name: str) -> Path:
        return self.directory / name

    def save_spec(self, spec: SpecArtifact) -> None:
        self._artifact_path("spec.md").write_text(spec.to_markdown(), encoding="utf-8")
        self.append("artifact_saved", {"artifact": "spec.md"})

    def get_spec(self) -> Optional[SpecArtifact]:
        p = self._artifact_path("spec.md")
        if not p.exists():
            return None
        return SpecArtifact.from_markdown(p.read_text(encoding="utf-8"))

    def save_eval(self, eval_: EvalArtifact) -> None:
        self._artifact_path("eval.md").write_text(eval_.to_markdown(), encoding="utf-8")
        self.append("artifact_saved", {"artifact": "eval.md", "sprint": eval_.sprint})

    def get_eval(self) -> Optional[EvalArtifact]:
        p = self._artifact_path("eval.md")
        if not p.exists():
            return None
        # eval.md is regenerated each sprint; we parse just what harness.py needs
        # (verdict + score) via the event log which stores the full structured data.
        events = self.get_events("eval_result")
        if not events:
            return None
        last = events[-1]["data"]
        return EvalArtifact(**last)

    def save_eval_structured(self, eval_: EvalArtifact) -> None:
        """Save eval both as markdown artifact and as a structured event."""
        self.save_eval(eval_)
        self.append("eval_result", eval_.model_dump())

    # ------------------------------------------------------------------
    # memory.md — Evaluator-written, bounded at MEMORY_MAX_LINES lines
    # ------------------------------------------------------------------

    def get_memory(self) -> str:
        """Return current memory.md contents, or empty string."""
        p = self._artifact_path("memory.md")
        if not p.exists():
            return ""
        return p.read_text(encoding="utf-8")

    def append_memory(self, entries: List[str]) -> None:
        """Append 1–3 bullet entries to memory.md, then trim to max lines."""
        p = self._artifact_path("memory.md")
        existing = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
        new_lines = [f"- {e.lstrip('- ')}" for e in entries]
        combined = existing + new_lines
        self._write_memory(combined)

    def trim_memory(self, max_lines: int = MEMORY_MAX_LINES) -> None:
        """Drop oldest lines if memory exceeds max_lines (LRU eviction)."""
        p = self._artifact_path("memory.md")
        if not p.exists():
            return
        lines = p.read_text(encoding="utf-8").splitlines()
        if len(lines) > max_lines:
            self._write_memory(lines[-max_lines:])

    def _write_memory(self, lines: list[str]) -> None:
        content = "\n".join(lines)
        if content and not content.endswith("\n"):
            content += "\n"
        self._artifact_path("memory.md").write_text(content, encoding="utf-8")
        # auto-trim after every write
        self.trim_memory()

    # ------------------------------------------------------------------
    # Inspection helper
    # ------------------------------------------------------------------

    def summary(self) -> str:
        events = self.get_events()
        task = ""
        for e in events:
            if e["event_type"] == "session_start":
                task = e["data"].get("task", "")
                break
        sprints = self.sprint_count()
        spec_exists = self._artifact_path("spec.md").exists()
        eval_exists = self._artifact_path("eval.md").exists()
        memory_lines = len(self.get_memory().splitlines())
        return (
            f"Session {self.session_id}\n"
            f"  Task: {task}\n"
            f"  Events: {len(events)}\n"
            f"  Sprints completed: {sprints}\n"
            f"  spec.md: {'yes' if spec_exists else 'no'}\n"
            f"  eval.md: {'yes' if eval_exists else 'no'}\n"
            f"  memory.md: {memory_lines} lines\n"
            f"  Directory: {self.directory}\n"
        )
