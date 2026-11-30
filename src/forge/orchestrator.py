"""The orchestrator: moves tasks through the pipeline, one gate at a time.

    PROPOSED --Architect--> PLANNED --Developer--> IMPLEMENTED --QA--> VERIFIED
             --Reviewer--> REVIEWED --HUMAN--> APPROVED --publish--> PUBLISHED

The model never decides what runs next — this code does. Agents only answer
narrow questions. Every step is recorded as an event before moving on, so a
run can be stopped at any point and resumed later.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path

from . import workspace
from .agents.llm_agents import Agent, Architect, Developer, Reviewer
from .agents.scout import Scout
from .budget import Budget, BudgetExceeded
from .gates.qa import run_tests
from .llm import LLM, LLMError
from .models import Status, Task
from .store import Repo, Store

Log = Callable[[str], None]

# Findings the Scout reports but agents must never implement. CI workflows run with
# the repository's secrets on push, so writing them stays a human job (the path guard
# in workspace.py blocks .github/workflows/ for the same reason).
HUMAN_ONLY_KINDS: dict[str, str] = {
    "missing-ci": "CI workflows run with repository secrets, so a human must write them "
                  "(see the Scout's description for what to add), then `forge reject` this task",
}


class Orchestrator:
    def __init__(self, store: Store, llm: LLM | None, home: Path, budget: Budget, log: Log = print):
        self.store = store
        self.llm = llm
        self.home = home
        self.budget = budget
        self.log = log

    # -- discovery -------------------------------------------------------
    def scout(self, repo_name: str | None = None) -> list[Task]:
        repos = self.store.repos()
        targets = [repos[repo_name]] if repo_name else list(repos.values())
        created = []
        for repo in targets:
            for finding in Scout().scan(repo.name, repo.path):
                task = self.store.propose(finding)
                if task:
                    created.append(task)
        return created

    # -- pipeline --------------------------------------------------------
    def run(self, task_id: str, until: Status = Status.REVIEWED) -> Task:
        task = self.store.find_task(task_id)
        repo = self.store.repos().get(task.repo)
        if repo is None:
            raise KeyError(f"repository '{task.repo}' is not registered")
        if task.kind in HUMAN_ONLY_KINDS:
            # Refuse before any LLM call: the path guard would reject the change anyway.
            raise PermissionError(f"task {task.id} ({task.kind}) is human-only: {HUMAN_ONLY_KINDS[task.kind]}")
        steps = {
            Status.PROPOSED: self._plan,
            Status.PLANNED: self._implement,
            Status.IMPLEMENTED: self._verify,
            Status.VERIFIED: self._review,
        }
        order = list(Status)
        while task.status in steps and order.index(task.status) < order.index(until):
            self.log(f"[{task.id}] {task.status.value} -> running {steps[task.status].__name__.strip('_')}")
            try:
                task = steps[task.status](task, repo)
            except BudgetExceeded as exc:
                self.log(f"[{task.id}] stopped: {exc}")
                break
            except (LLMError, workspace.WorkspaceError) as exc:
                task = self.store.record(task.id, "task.failed", {"reason": str(exc)})
                self.log(f"[{task.id}] failed: {exc}")
                break
        return task

    def _call(self, agent: Agent, task: Task, fn: Callable, *args):
        if self.llm is None:
            raise LLMError("no LLM configured (install 'forge[llm]' and set ANTHROPIC_API_KEY)")
        self.budget.check()
        try:
            return fn(*args)
        finally:
            r = agent.last_response
            if r is not None:
                self.budget.record(task.id, agent.name, r.model, r.input_tokens, r.output_tokens)

    def worktree_path(self, task: Task) -> Path:
        return self.home / "worktrees" / f"{task.repo}-{task.id}"

    def _plan(self, task: Task, repo: Repo) -> Task:
        agent = Architect(self.llm)  # type: ignore[arg-type]
        plan = self._call(agent, task, agent.plan, task, Path(repo.path))
        return self.store.record(task.id, "task.planned", {"plan": plan})

    def _implement(self, task: Task, repo: Repo) -> Task:
        wt = workspace.create(repo.path, self.worktree_path(task), task.id, repo.base_branch)
        agent = Developer(self.llm)  # type: ignore[arg-type]
        files = self._call(agent, task, agent.implement, task, task.plan or {}, wt)
        written = workspace.write_files(wt, files)
        workspace.commit_all(wt, f"forge: {task.title}\n\nTask {task.id} ({task.kind})")
        diff = workspace.diff(wt, repo.base_branch)
        self.log(f"[{task.id}] wrote {len(written)} file(s) on {workspace.branch_name(task.id)}")
        return self.store.record(task.id, "task.implemented",
                                 {"branch": workspace.branch_name(task.id), "diff": diff})

    def _verify(self, task: Task, repo: Repo) -> Task:
        qa = run_tests(self.worktree_path(task), repo.test_command)
        if qa["passed"]:
            return self.store.record(task.id, "task.verified", {"qa": qa})
        return self.store.record(task.id, "task.failed",
                                 {"qa": qa, "reason": f"tests failed (exit {qa['exit_code']})"})

    def _review(self, task: Task, repo: Repo) -> Task:
        agent = Reviewer(self.llm)  # type: ignore[arg-type]
        review = self._call(agent, task, agent.review, task, task.diff or "", task.qa or {})
        if review["verdict"] == "approve":
            return self.store.record(task.id, "task.reviewed", {"review": review})
        return self.store.record(task.id, "task.failed",
                                 {"review": review, "reason": f"reviewer requested changes: {review.get('summary', '')}"})

    # -- human gates -------------------------------------------------------
    def approve(self, task_id: str, by: str) -> Task:
        task = self.store.find_task(task_id)
        return self.store.record(task.id, "task.approved", {"by": by})

    def reject(self, task_id: str, reason: str) -> Task:
        task = self.store.find_task(task_id)
        return self.store.record(task.id, "task.rejected", {"reason": reason})

    def retry(self, task_id: str) -> Task:
        task = self.store.find_task(task_id)
        return self.store.record(task.id, "task.retried", {})

    def publish(self, task_id: str) -> Task:
        """Push the branch and open a DRAFT pull request. Only APPROVED tasks."""
        task = self.store.find_task(task_id)
        if task.status != Status.APPROVED:
            raise PermissionError(f"task {task.id} is {task.status.value}; only approved tasks can be published")
        repo = self.store.repos()[task.repo]
        wt = self.worktree_path(task)
        workspace.git(wt, "push", "-u", "origin", task.branch or workspace.branch_name(task.id))
        body = pr_body(task)
        proc = subprocess.run(
            ["gh", "pr", "create", "--draft", "--base", repo.base_branch, "--head", task.branch or "",
             "--title", task.title, "--body", body],
            cwd=wt, capture_output=True, text=True, encoding="utf-8", errors="replace",
        )
        if proc.returncode != 0:
            raise workspace.WorkspaceError(f"gh pr create failed: {proc.stderr.strip()}")
        url = proc.stdout.strip().splitlines()[-1]
        return self.store.record(task.id, "task.published", {"pr_url": url})


def pr_body(task: Task) -> str:
    plan = task.plan or {}
    review = task.review or {}
    qa = task.qa or {}
    steps = "\n".join(f"- {s}" for s in plan.get("steps", []))
    issues = "\n".join(f"- **{i.get('severity')}** `{i.get('file')}`: {i.get('comment')}"
                       for i in review.get("issues", [])) or "- none"
    return f"""## Why
{task.description}

## What changed
{plan.get('summary', '')}

{steps}

## Verification
- Tests: {'passed' if qa.get('passed') else 'not run'} (exit {qa.get('exit_code')}, {qa.get('duration_s')}s)
- Independent review: **{review.get('verdict', 'n/a')}** — {review.get('summary', '')}

Reviewer notes:
{issues}

---
Prepared by [FORGE](https://github.com/githubsouf/forge) (task `{task.id}`), reviewed and approved by a human before opening.
"""
