"""Domain model: tasks, their lifecycle, and the rules for moving between states.

A task is never mutated directly. Every change is an *event* appended to the
store (see ``store.py``); the current ``Task`` is a projection rebuilt by
replaying those events. This keeps a complete, replayable history of every
decision FORGE made — the foundation for time-travel debugging later (Chronos).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class Status(StrEnum):
    PROPOSED = "proposed"  # Scout found it; nobody has looked at it yet
    PLANNED = "planned"  # Architect produced an implementation plan
    IMPLEMENTED = "implemented"  # Developer produced a change on a branch
    VERIFIED = "verified"  # QA gate passed (tests green)
    REVIEWED = "reviewed"  # Independent reviewer approved the diff
    APPROVED = "approved"  # A human approved it — the only way to get here
    PUBLISHED = "published"  # Pushed + draft PR opened
    REJECTED = "rejected"  # Human or reviewer said no (terminal)
    FAILED = "failed"  # A gate failed; can be retried from PROPOSED


# Allowed forward transitions. Anything not listed here is a bug and is refused.
TRANSITIONS: dict[Status, set[Status]] = {
    Status.PROPOSED: {Status.PLANNED, Status.REJECTED, Status.FAILED},
    Status.PLANNED: {Status.IMPLEMENTED, Status.REJECTED, Status.FAILED},
    # -> PLANNED is the repair loop: tests failed or the reviewer asked for changes,
    # so the Developer gets the feedback and revises (bounded by max_attempts).
    Status.IMPLEMENTED: {Status.VERIFIED, Status.PLANNED, Status.REJECTED, Status.FAILED},
    Status.VERIFIED: {Status.REVIEWED, Status.PLANNED, Status.REJECTED, Status.FAILED},
    Status.REVIEWED: {Status.APPROVED, Status.REJECTED, Status.FAILED},
    Status.APPROVED: {Status.PUBLISHED, Status.REJECTED, Status.FAILED},
    Status.PUBLISHED: set(),
    Status.REJECTED: set(),
    Status.FAILED: {Status.PROPOSED},  # retry
}

# Event type -> status it moves the task into.
EVENT_STATUS: dict[str, Status] = {
    "task.proposed": Status.PROPOSED,
    "task.planned": Status.PLANNED,
    "task.revision_requested": Status.PLANNED,
    "task.implemented": Status.IMPLEMENTED,
    "task.verified": Status.VERIFIED,
    "task.reviewed": Status.REVIEWED,
    "task.approved": Status.APPROVED,
    "task.published": Status.PUBLISHED,
    "task.rejected": Status.REJECTED,
    "task.failed": Status.FAILED,
    "task.retried": Status.PROPOSED,
}


class TransitionError(ValueError):
    """Raised when an event would move a task through a forbidden transition."""


def can_transition(src: Status, dst: Status) -> bool:
    return dst in TRANSITIONS[src]


@dataclass
class Finding:
    """Something the Scout noticed in a repository. Becomes a Task when proposed."""

    repo: str
    kind: str  # e.g. "missing-tests", "todo", "long-function"
    title: str
    description: str
    priority: int = 3  # 1 = most important, 5 = least
    files: list[str] = field(default_factory=list)

    @property
    def fingerprint(self) -> str:
        """Stable id so re-running the Scout never creates duplicate tasks."""
        raw = "|".join([self.repo, self.kind, self.title, *sorted(self.files)])
        return hashlib.sha256(raw.encode()).hexdigest()[:10]


@dataclass
class Task:
    id: str
    repo: str
    kind: str
    title: str
    description: str
    priority: int
    files: list[str]
    status: Status = Status.PROPOSED
    plan: dict[str, Any] | None = None
    branch: str | None = None
    diff: str | None = None
    qa: dict[str, Any] | None = None
    review: dict[str, Any] | None = None
    pr_url: str | None = None
    reason: str | None = None  # why it was rejected/failed
    feedback: dict[str, Any] | None = None  # what the next revision must fix (repair loop)
    lesson: dict[str, Any] | None = None  # Developer's lesson from a revision, kept until verified
    attempts: int = 0  # implementations since the task was (re)proposed
    cost_usd: float = 0.0
    updated_at: str = ""

    def apply(self, event_type: str, payload: dict[str, Any], ts: str) -> None:
        """Fold one event into this task (used when replaying history)."""
        if event_type == "llm.usage":
            self.cost_usd += float(payload.get("cost_usd", 0.0))
            return
        target = EVENT_STATUS.get(event_type)
        if target is None:
            return  # informational event (notes, etc.)
        if event_type != "task.proposed" and not can_transition(self.status, target):
            raise TransitionError(f"{self.id}: {self.status.value} -> {target.value} is not allowed")
        self.status = target
        self.updated_at = ts
        for key in ("plan", "branch", "diff", "qa", "review", "pr_url", "reason", "feedback", "lesson"):
            if key in payload:
                setattr(self, key, payload[key])
        if event_type == "task.implemented":
            self.attempts += 1
        if event_type == "task.retried":
            self.reason = None
            self.feedback = None
            self.lesson = None
            self.attempts = 0
