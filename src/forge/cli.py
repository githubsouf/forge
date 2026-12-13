"""Command-line interface: ``forge <command>``. Run ``forge --help`` for the list."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import sys
from pathlib import Path

from . import __version__
from .budget import Budget
from .llm import LLMError, make_llm
from .models import Status
from .orchestrator import Orchestrator
from .report import render_markdown
from .store import Repo, Store
from .workspace import WorkspaceError, git


def forge_home() -> Path:
    return Path(os.environ.get("FORGE_HOME", Path.home() / ".forge"))


def build(args: argparse.Namespace, need_llm: bool = False) -> Orchestrator:
    home = forge_home()
    store = Store(home / "forge.db")
    llm = None
    if need_llm:
        llm = make_llm(args.provider, args.model, args.effort)
    return Orchestrator(store, llm, home, Budget(store, args.budget),
                        max_attempts=getattr(args, "max_attempts", 3))


def cmd_repo_add(args) -> int:
    path = Path(args.path).resolve()
    if not (path / ".git").exists():
        print(f"error: {path} is not a git repository", file=sys.stderr)
        return 2
    base = args.base or git(path, "rev-parse", "--abbrev-ref", "HEAD").strip()
    repo = Repo(name=args.name or path.name, path=str(path), test_command=args.test_cmd or "", base_branch=base,
                sandbox_image=args.sandbox_image or "")
    build(args).store.add_repo(repo)
    print(f"registered {repo.name} ({repo.path}) base={repo.base_branch} tests={repo.test_command or '-'} "
          f"sandbox={repo.sandbox_image or 'host'}")
    return 0


def cmd_repo_sandbox(args) -> int:
    image = "" if args.off else args.image
    repo = build(args).store.update_repo(args.name, sandbox_image=image)
    where = f"in Docker image {image} with no network" if image else "on the host (credentials stripped, network on)"
    print(f"{repo.name}: tests now run {where}")
    return 0


def cmd_repo_list(args) -> int:
    repos = build(args).store.repos()
    if not repos:
        print("no repositories registered — try: forge repo add <path> --test-cmd 'pytest -q'")
    for r in repos.values():
        print(f"{r.name:24} {r.base_branch:10} {r.test_command or '-':24} {r.sandbox_image or 'host':20} {r.path}")
    return 0


def cmd_scout(args) -> int:
    created = build(args).scout(args.repo)
    print(f"{len(created)} new task(s)")
    for t in created:
        print(f"  {t.id}  P{t.priority}  [{t.repo}] {t.title}")
    return 0


def cmd_report(args) -> int:
    print(render_markdown(build(args).store))
    return 0


def cmd_tasks(args) -> int:
    status = Status(args.status) if args.status else None
    tasks = build(args).store.tasks(status=status, repo=args.repo)
    for t in tasks:
        print(f"{t.id}  P{t.priority}  {t.status.value:11} [{t.repo}] {t.title}")
    if not tasks:
        print("no tasks")
    return 0


def cmd_show(args) -> int:
    t = build(args).store.find_task(args.id)
    print(f"{t.id}  {t.title}\nrepo={t.repo} kind={t.kind} priority=P{t.priority} status={t.status.value} "
          f"attempts={t.attempts} cost=${t.cost_usd:.4f}")
    print(f"\n{t.description}")
    if t.reason:
        print(f"\nreason: {t.reason}")
    if t.plan:
        print("\n--- plan ---\n" + json.dumps(t.plan, indent=2))
    if t.feedback:
        print(f"\n--- next revision must address {t.feedback['source']} feedback ---")
    if t.qa:
        print(f"\n--- tests: {'PASS' if t.qa['passed'] else 'FAIL'} (exit {t.qa['exit_code']}, {t.qa.get('sandbox', 'host')}) ---")
    if t.review:
        print(f"\n--- review: {t.review['verdict']} ---\n{t.review.get('summary', '')}")
    if t.diff and args.diff:
        print("\n--- diff ---\n" + t.diff)
    if t.pr_url:
        print(f"\nPR: {t.pr_url}")
    return 0


def cmd_run(args) -> int:
    t = build(args, need_llm=True).run(args.id, until=Status(args.until))
    print(f"{t.id} is now {t.status.value}" + (f" ({t.reason})" if t.reason else ""))
    return 0 if t.status != Status.FAILED else 1


def cmd_approve(args) -> int:
    t = build(args).approve(args.id, by=getpass.getuser())
    print(f"{t.id} approved — publish with: forge publish {t.id}")
    return 0


def cmd_reject(args) -> int:
    t = build(args).reject(args.id, args.reason, lesson=args.lesson)
    print(f"{t.id} rejected" + (" (reason saved as a lesson)" if args.lesson else ""))
    return 0


def cmd_lessons(args) -> int:
    store = build(args).store
    if args.lessons_cmd == "add":
        if args.repo not in store.repos():
            raise KeyError(f"repository '{args.repo}' is not registered")
        lesson = store.learn(args.repo, args.text, "human")
        print(f"#{lesson.seq} saved" if lesson else "already known (or empty), nothing saved")
        return 0
    if args.lessons_cmd == "forget":
        lesson = store.forget(args.seq)
        print(f"#{lesson.seq} forgotten: {lesson.text}")
        return 0
    lessons = store.lessons(args.repo)
    for x in lessons:
        print(f"#{x.seq:<5} {x.repo:16} {x.source:7} {x.text}")
    if not lessons:
        print("no lessons yet - they are recorded when a revision fixes a failure, or with: forge lessons add <repo> <text>")
    return 0


def cmd_retry(args) -> int:
    t = build(args).retry(args.id)
    print(f"{t.id} back to {t.status.value}")
    return 0


def cmd_publish(args) -> int:
    t = build(args).publish(args.id)
    print(f"{t.id} published: {t.pr_url}")
    return 0


def cmd_log(args) -> int:
    store = build(args).store
    events = store.events(stream=f"task:{store.find_task(args.id).id}") if args.id else store.events()
    for ev in events:
        brief = {k: v for k, v in ev.payload.items() if k not in ("diff", "plan", "qa", "review", "description")}
        print(f"{ev.seq:5} {ev.ts} {ev.stream:18} {ev.type:16} {json.dumps(brief)[:110]}")
    return 0


def cmd_budget(args) -> int:
    b = build(args).budget
    print(f"spent today: ${b.spent_today():.4f} / ${b.daily_limit_usd:.2f}  (remaining ${b.remaining():.4f})")
    return 0


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="forge", description="FORGE — autonomous software engineering infrastructure")
    p.add_argument("--version", action="version", version=f"forge {__version__}")
    p.add_argument("--budget", type=float, default=float(os.environ.get("FORGE_DAILY_BUDGET", 5.0)),
                   help="daily LLM spend cap in USD (default 5, env FORGE_DAILY_BUDGET)")
    p.add_argument("--provider", default=os.environ.get("FORGE_PROVIDER"), choices=["anthropic", "mistral"],
                   help="LLM provider (default: whichever of ANTHROPIC_API_KEY / MISTRAL_API_KEY is set)")
    p.add_argument("--model", default=os.environ.get("FORGE_MODEL"),
                   help="model id (default: claude-opus-5-5 or mistral-medium-latest)")
    p.add_argument("--effort", default=os.environ.get("FORGE_EFFORT", "high"),
                   choices=["low", "medium", "high", "xhigh", "max"])
    sub = p.add_subparsers(dest="cmd", required=True)

    repo = sub.add_parser("repo", help="manage watched repositories").add_subparsers(dest="repo_cmd", required=True)
    a = repo.add_parser("add", help="register a local git repository")
    a.add_argument("path")
    a.add_argument("--name")
    a.add_argument("--test-cmd", help="command that runs the test suite, e.g. 'pytest -q'")
    a.add_argument("--base", help="base branch (default: current branch)")
    a.add_argument("--sandbox-image", help="Docker image to run the tests in, with no network (default: host)")
    a.set_defaults(fn=cmd_repo_add)
    sb = repo.add_parser("sandbox", help="run a repository's tests in a Docker sandbox, or back on the host")
    sb.add_argument("name")
    g = sb.add_mutually_exclusive_group(required=True)
    g.add_argument("--image", help="Docker image with the project's dependencies installed")
    g.add_argument("--off", action="store_true", help="run on the host again")
    sb.set_defaults(fn=cmd_repo_sandbox)
    repo.add_parser("list", help="list registered repositories").set_defaults(fn=cmd_repo_list)

    s = sub.add_parser("scout", help="discover tasks in registered repositories (free, no LLM)")
    s.add_argument("--repo")
    s.set_defaults(fn=cmd_scout)

    t = sub.add_parser("tasks", help="list tasks")
    t.add_argument("--status", choices=[x.value for x in Status])
    t.add_argument("--repo")
    t.set_defaults(fn=cmd_tasks)

    sh = sub.add_parser("show", help="show one task")
    sh.add_argument("id")
    sh.add_argument("--diff", action="store_true")
    sh.set_defaults(fn=cmd_show)

    r = sub.add_parser("run", help="plan -> implement -> test -> review a task (uses the LLM)")
    r.add_argument("id")
    r.add_argument("--until", default="reviewed",
                   choices=["planned", "implemented", "verified", "reviewed"])
    r.add_argument("--max-attempts", type=int, default=int(os.environ.get("FORGE_MAX_ATTEMPTS", 3)),
                   help="implementations allowed before failing; failing tests or review feedback "
                        "go back to the developer in between (default 3, env FORGE_MAX_ATTEMPTS)")
    r.set_defaults(fn=cmd_run)

    for name, fn, helptext in [("approve", cmd_approve, "human approval (required before publish)"),
                               ("retry", cmd_retry, "send a failed task back to proposed"),
                               ("publish", cmd_publish, "push branch + open a draft PR (approved tasks only)")]:
        c = sub.add_parser(name, help=helptext)
        c.add_argument("id")
        c.set_defaults(fn=fn)

    rj = sub.add_parser("reject", help="reject a task")
    rj.add_argument("id")
    rj.add_argument("--reason", default="rejected by human")
    rj.add_argument("--lesson", action="store_true", help="also save the reason as a lesson for future runs")
    rj.set_defaults(fn=cmd_reject)

    ls = sub.add_parser("lessons", help="lessons learned per repository (list, add, forget)")
    ls.add_argument("--repo")
    ls.set_defaults(fn=cmd_lessons, lessons_cmd="list")
    lsub = ls.add_subparsers(dest="lessons_cmd")
    la = lsub.add_parser("add", help="teach FORGE a rule for one repository")
    la.add_argument("repo")
    la.add_argument("text")
    lf = lsub.add_parser("forget", help="retire a lesson by its number")
    lf.add_argument("seq", type=int)

    lg = sub.add_parser("log", help="show the event log (all, or one task)")
    lg.add_argument("id", nargs="?")
    lg.set_defaults(fn=cmd_log)

    sub.add_parser("budget", help="show today's LLM spend").set_defaults(fn=cmd_budget)
    sub.add_parser("report", help="markdown report of open findings per repository").set_defaults(fn=cmd_report)
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        return args.fn(args)
    except (KeyError, PermissionError, WorkspaceError, ValueError, LLMError) as exc:
        print(f"error: {exc.args[0] if exc.args else exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
