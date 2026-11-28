"""LLM-backed agents: Architect, Developer and Reviewer.

Each agent is a single, focused LLM call with a narrow contract (JSON in,
JSON out). The orchestrator — not the model — decides what happens next.

Independence rule (docs/adr/0002-independent-reviewer.md): the Reviewer is
never shown the Architect's plan or the Developer's reasoning. It sees only
the task, the diff and the test results, exactly like a human reviewer would.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..llm import LLM, LLMError, LLMResponse, extract_json
from ..models import Task

MAX_FILE_CHARS = 60_000
MAX_TREE_ENTRIES = 300


def repo_tree(root: Path) -> str:
    from .scout import iter_files

    entries = sorted(p.relative_to(root).as_posix() for p in iter_files(root))
    if len(entries) > MAX_TREE_ENTRIES:
        entries = entries[:MAX_TREE_ENTRIES] + [f"... ({len(entries) - MAX_TREE_ENTRIES} more)"]
    return "\n".join(entries)


def read_files(root: Path, paths: list[str]) -> str:
    chunks = []
    for rel in paths:
        p = (root / rel).resolve()
        if not p.is_relative_to(root.resolve()) or not p.is_file():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if len(text) > MAX_FILE_CHARS:
            text = text[:MAX_FILE_CHARS] + "\n... [truncated]"
        chunks.append(f"<file path=\"{rel}\">\n{text}\n</file>")
    return "\n\n".join(chunks) or "(no files)"


def task_block(task: Task) -> str:
    return f"<task id=\"{task.id}\" kind=\"{task.kind}\">\n<title>{task.title}</title>\n<description>{task.description}</description>\n</task>"


class Agent:
    name = "agent"
    system = ""

    def __init__(self, llm: LLM):
        self.llm = llm
        self.last_response: LLMResponse | None = None

    def ask(self, prompt: str, max_tokens: int = 32000) -> dict[str, Any]:
        self.last_response = self.llm.complete(self.system, prompt, max_tokens=max_tokens)
        return extract_json(self.last_response.text)


class Architect(Agent):
    name = "architect"
    system = (
        "You are the Architect in FORGE, an autonomous software engineering system. "
        "You turn a task into a small, safe, concrete implementation plan for another engineer. "
        "Prefer the smallest change that fully solves the task. Never plan changes to secrets, "
        "CI credentials or unrelated files. Reply with one JSON object only."
    )

    def plan(self, task: Task, root: Path) -> dict[str, Any]:
        prompt = f"""{task_block(task)}

<repository_tree>
{repo_tree(root)}
</repository_tree>

<relevant_files>
{read_files(root, task.files)}
</relevant_files>

Return JSON with exactly these keys:
{{"summary": str, "steps": [str], "files_to_change": [str], "files_to_read": [str], "risks": [str], "test_strategy": str}}
`files_to_change` and `files_to_read` are repository-relative paths."""
        plan = self.ask(prompt, max_tokens=16000)
        for key in ("summary", "steps", "files_to_change"):
            if key not in plan:
                raise LLMError(f"architect plan missing '{key}'")
        return plan


class Developer(Agent):
    name = "developer"
    system = (
        "You are the Developer in FORGE. You implement an approved plan exactly, writing complete, "
        "production-quality files. Keep the existing code style. Add or update tests for the change. "
        "Reply with one JSON object only; file contents must be the full new file, never a diff or excerpt."
    )

    def implement(self, task: Task, plan: dict[str, Any], root: Path) -> list[dict[str, str]]:
        paths = list(dict.fromkeys([*plan.get("files_to_change", []), *plan.get("files_to_read", []), *task.files]))
        prompt = f"""{task_block(task)}

<plan>
{json.dumps(plan, indent=2)}
</plan>

<repository_tree>
{repo_tree(root)}
</repository_tree>

<current_files>
{read_files(root, paths)}
</current_files>

Return JSON: {{"files": [{{"path": str, "content": str}}], "notes": str}}
Include every file you create or modify, with its complete content."""
        result = self.ask(prompt, max_tokens=64000)
        files = result.get("files")
        if not isinstance(files, list) or not files:
            raise LLMError("developer returned no files")
        for f in files:
            if not isinstance(f, dict) or not isinstance(f.get("path"), str) or not isinstance(f.get("content"), str):
                raise LLMError(f"developer returned a malformed file entry: {str(f)[:120]}")
        return files


class Reviewer(Agent):
    name = "reviewer"
    system = (
        "You are an independent code reviewer in FORGE. You did not write this change and have no "
        "stake in it. Judge only what is in front of you: does the diff correctly and safely do what "
        "the task asks, without unrelated changes? Be specific and skeptical. Reply with one JSON object only."
    )

    def review(self, task: Task, diff: str, qa: dict[str, Any]) -> dict[str, Any]:
        prompt = f"""{task_block(task)}

<diff>
{diff}
</diff>

<test_results exit_code="{qa.get('exit_code')}" passed="{qa.get('passed')}">
{qa.get('output_tail', '')}
</test_results>

Return JSON: {{"verdict": "approve" | "request_changes", "summary": str,
"issues": [{{"severity": "blocker" | "major" | "minor", "file": str, "comment": str}}]}}
Use "approve" only if there are no blocker or major issues."""
        review = self.ask(prompt, max_tokens=16000)
        if review.get("verdict") not in ("approve", "request_changes"):
            raise LLMError(f"reviewer returned an invalid verdict: {review.get('verdict')!r}")
        return review
