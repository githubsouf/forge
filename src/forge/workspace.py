"""Isolated git workspaces: every task gets its own worktree and branch.

Agents never touch your checked-out working copy. A task's changes live on
``forge/<task-id>`` in a separate worktree under FORGE_HOME, so a bad change
can be thrown away with zero impact on anything else.
"""

from __future__ import annotations

import subprocess
from pathlib import Path, PurePosixPath

# CI workflows run with repository secrets; agent instruction files steer every future
# agent run (including FORGE's own reviewer), so an agent must never write either.
FORBIDDEN_PREFIXES = (".git/", ".github/workflows/", ".claude/", ".cursor/")
FORBIDDEN_NAMES = {".env", ".npmrc", ".pypirc", "id_rsa", "id_ed25519",
                   "AGENTS.md", "CLAUDE.md", "GEMINI.md", ".cursorrules"}


class WorkspaceError(RuntimeError):
    pass


class EmptyChange(WorkspaceError):
    """The agent's files are identical to what is already committed."""


def git(cwd: str | Path, *args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise WorkspaceError(f"git {' '.join(args)} failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc.stdout


def branch_name(task_id: str) -> str:
    return f"forge/{task_id}"


def create(repo_path: str | Path, worktree: Path, task_id: str, base: str) -> Path:
    remove(repo_path, worktree, task_id)  # clean slate on retry
    worktree.parent.mkdir(parents=True, exist_ok=True)
    git(repo_path, "worktree", "add", "-b", branch_name(task_id), str(worktree), base)
    return worktree


def remove(repo_path: str | Path, worktree: Path, task_id: str) -> None:
    if worktree.exists():
        try:
            git(repo_path, "worktree", "remove", "--force", str(worktree))
        except WorkspaceError:
            pass
    git(repo_path, "worktree", "prune")
    try:
        git(repo_path, "branch", "-D", branch_name(task_id))
    except WorkspaceError:
        pass  # branch did not exist


def safe_path(root: Path, rel: str) -> Path:
    """Validate a path proposed by an agent. Refuses escapes and sensitive files."""
    norm = PurePosixPath(rel.replace("\\", "/"))
    if norm.is_absolute() or ".." in norm.parts or not norm.parts:
        raise WorkspaceError(f"refusing path outside the repository: {rel!r}")
    posix = norm.as_posix()
    if posix.startswith(FORBIDDEN_PREFIXES) or norm.name in FORBIDDEN_NAMES:
        raise WorkspaceError(f"refusing to write protected path: {rel!r}")
    target = (root / posix).resolve()
    if not target.is_relative_to(root.resolve()):
        raise WorkspaceError(f"refusing path outside the repository: {rel!r}")
    return target


def write_files(root: Path, files: list[dict[str, str]]) -> list[str]:
    written = []
    for f in files:
        target = safe_path(root, f["path"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f["content"], encoding="utf-8", newline="")
        written.append(f["path"])
    return written


def read_at(repo_path: str | Path, ref: str, rel: str) -> str:
    """A file's content at ``ref`` (not the working copy), or "" if it does not exist there."""
    try:
        return git(repo_path, "show", f"{ref}:{rel}")
    except WorkspaceError:
        return ""


def reset_to_head(worktree: Path) -> None:
    """Drop everything the last test run left behind (caches, build output, edits to
    tracked files), so a revision commits only what the agent wrote."""
    git(worktree, "reset", "-q", "--hard", "HEAD")
    git(worktree, "clean", "-q", "-fdx")


def commit_all(worktree: Path, message: str) -> str:
    git(worktree, "add", "-A")
    if not git(worktree, "status", "--porcelain").strip():
        raise EmptyChange("the change is empty — nothing to commit")
    git(worktree, "-c", "user.name=FORGE", "-c", "user.email=forge@localhost", "commit", "-q", "-m", message)
    return git(worktree, "rev-parse", "HEAD").strip()


def diff(worktree: Path, base: str) -> str:
    return git(worktree, "diff", f"{base}...HEAD")
