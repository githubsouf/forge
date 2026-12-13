"""Persistent, append-only event store backed by SQLite.

Design rule: rows in ``events`` are never updated or deleted. Every piece of
state FORGE shows you (tasks, registered repos, budget spent) is derived by
replaying events. See docs/adr/0001-event-sourced-state.md.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .models import EVENT_STATUS, Finding, Status, Task, TransitionError, can_transition

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    seq      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts       TEXT NOT NULL,
    stream   TEXT NOT NULL,          -- 'task:<id>', 'repo:<name>', 'system'
    type     TEXT NOT NULL,
    payload  TEXT NOT NULL           -- JSON
);
CREATE INDEX IF NOT EXISTS ix_events_stream ON events(stream, seq);
"""


MAX_LESSON_CHARS = 300


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class Event:
    seq: int
    ts: str
    stream: str
    type: str
    payload: dict[str, Any]


@dataclass
class Repo:
    name: str
    path: str
    test_command: str
    base_branch: str
    sandbox_image: str = ""  # Docker image for the QA gate; "" = run on the host


@dataclass
class Lesson:
    """Reusable guidance for one repository, recorded only once a fix it describes was verified."""

    seq: int
    ts: str
    repo: str
    text: str
    source: str  # "tests" | "review" | "human"
    task: str | None


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    # -- low level -------------------------------------------------------
    def append(self, stream: str, type_: str, payload: dict[str, Any] | None = None) -> Event:
        ts = now()
        body = json.dumps(payload or {}, sort_keys=True)
        with self.db:
            cur = self.db.execute(
                "INSERT INTO events(ts, stream, type, payload) VALUES (?,?,?,?)",
                (ts, stream, type_, body),
            )
        return Event(cur.lastrowid, ts, stream, type_, payload or {})

    def events(self, stream: str | None = None, prefix: str | None = None) -> Iterator[Event]:
        sql, args = "SELECT seq, ts, stream, type, payload FROM events", ()
        if stream is not None:
            sql, args = sql + " WHERE stream = ?", (stream,)
        elif prefix is not None:
            sql, args = sql + " WHERE stream LIKE ?", (prefix + "%",)
        for seq, ts, st, ty, body in self.db.execute(sql + " ORDER BY seq", args):
            yield Event(seq, ts, st, ty, json.loads(body))

    # -- repos -----------------------------------------------------------
    def add_repo(self, repo: Repo) -> None:
        self.append(f"repo:{repo.name}", "repo.added", repo.__dict__)

    def repos(self) -> dict[str, Repo]:
        out: dict[str, Repo] = {}
        for ev in self.events(prefix="repo:"):
            if ev.type == "repo.added":
                out[ev.payload["name"]] = Repo(**ev.payload)
            elif ev.type == "repo.updated" and ev.payload["name"] in out:
                fields = {k: v for k, v in ev.payload.items() if k in Repo.__dataclass_fields__}
                out[ev.payload["name"]] = Repo(**{**out[ev.payload["name"]].__dict__, **fields})
            elif ev.type == "repo.removed":
                out.pop(ev.payload["name"], None)
        return out

    def update_repo(self, name: str, **fields: Any) -> Repo:
        if name not in self.repos():
            raise KeyError(f"repository '{name}' is not registered")
        self.append(f"repo:{name}", "repo.updated", {"name": name, **fields})
        return self.repos()[name]

    # -- lessons ---------------------------------------------------------
    def learn(self, repo: str, text: str, source: str, task: str | None = None) -> Lesson | None:
        """Record a lesson. Returns None for empty text or one already known (case-insensitive)."""
        text = " ".join(text.split())[:MAX_LESSON_CHARS]
        if not text or any(_norm(x.text) == _norm(text) for x in self.lessons(repo)):
            return None
        ev = self.append(f"lesson:{repo}", "lesson.learned", {"text": text, "source": source, "task": task})
        return Lesson(ev.seq, ev.ts, repo, text, source, task)

    def forget(self, seq: int) -> Lesson:
        for lesson in self.lessons():
            if lesson.seq == seq:
                self.append(f"lesson:{lesson.repo}", "lesson.forgotten", {"seq": seq})
                return lesson
        raise KeyError(f"no active lesson #{seq}")

    def lessons(self, repo: str | None = None) -> list[Lesson]:
        live: dict[int, Lesson] = {}
        for ev in self.events(stream=f"lesson:{repo}") if repo else self.events(prefix="lesson:"):
            if ev.type == "lesson.learned":
                p = ev.payload
                live[ev.seq] = Lesson(ev.seq, ev.ts, ev.stream[7:], p["text"], p["source"], p.get("task"))
            elif ev.type == "lesson.forgotten":
                live.pop(ev.payload["seq"], None)
        return list(live.values())

    # -- tasks -----------------------------------------------------------
    def propose(self, finding: Finding) -> Task | None:
        """Turn a finding into a task. Returns None if it already exists (dedupe)."""
        tid = finding.fingerprint
        if self.get_task(tid) is not None:
            return None
        self.append(
            f"task:{tid}",
            "task.proposed",
            {
                "repo": finding.repo,
                "kind": finding.kind,
                "title": finding.title,
                "description": finding.description,
                "priority": finding.priority,
                "files": finding.files,
            },
        )
        return self.get_task(tid)

    def record(self, task_id: str, type_: str, payload: dict[str, Any] | None = None) -> Task:
        """Append a task event after checking the transition is legal."""
        task = self.get_task(task_id)
        if task is None:
            raise KeyError(task_id)
        target = EVENT_STATUS.get(type_)
        if target is not None and not can_transition(task.status, target):
            raise TransitionError(f"{task_id}: {task.status.value} -> {target.value} is not allowed")
        self.append(f"task:{task_id}", type_, payload)
        return self.get_task(task_id)  # type: ignore[return-value]

    def get_task(self, task_id: str) -> Task | None:
        task: Task | None = None
        for ev in self.events(stream=f"task:{task_id}"):
            if ev.type == "task.proposed":
                p = ev.payload
                task = Task(
                    id=task_id,
                    repo=p["repo"],
                    kind=p["kind"],
                    title=p["title"],
                    description=p["description"],
                    priority=p["priority"],
                    files=p.get("files", []),
                    updated_at=ev.ts,
                )
            elif task is not None:
                task.apply(ev.type, ev.payload, ev.ts)
        return task

    def find_task(self, prefix: str) -> Task:
        """Resolve a (possibly abbreviated) task id, like git does for hashes."""
        ids = {ev.stream[5:] for ev in self.events(prefix=f"task:{prefix}")}
        if not ids:
            raise KeyError(f"no task matches '{prefix}'")
        if len(ids) > 1:
            raise KeyError(f"'{prefix}' is ambiguous: {', '.join(sorted(ids))}")
        return self.get_task(ids.pop())  # type: ignore[return-value]

    def tasks(self, status: Status | None = None, repo: str | None = None) -> list[Task]:
        ids: list[str] = []
        for ev in self.events(prefix="task:"):
            tid = ev.stream[5:]
            if tid not in ids:
                ids.append(tid)
        out = [t for t in (self.get_task(i) for i in ids) if t is not None]
        if status is not None:
            out = [t for t in out if t.status == status]
        if repo is not None:
            out = [t for t in out if t.repo == repo]
        return sorted(out, key=lambda t: (t.priority, t.id))


def _norm(text: str) -> str:
    return " ".join(text.lower().split()).rstrip(".")


__all__ = ["Store", "Repo", "Lesson", "Event", "TransitionError", "now"]
