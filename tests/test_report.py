from datetime import UTC, datetime

from forge.cli import main
from forge.models import Finding
from forge.report import render_markdown
from forge.store import Repo

NOW = datetime(2026, 12, 7, 7, 0, tzinfo=UTC)


def finding(repo, kind, title, files=None):
    return Finding(repo=repo, kind=kind, title=title, description=f"why: {title} | needed", priority=2, files=files or [])


def test_report_lists_open_findings_per_repo(store):
    store.add_repo(Repo(name="alpha", path="/a", test_command="", base_branch="main"))
    store.add_repo(Repo(name="beta", path="/b", test_command="", base_branch="main"))
    store.propose(finding("alpha", "missing-license", "Add a LICENSE"))
    store.propose(finding("alpha", "missing-ci", "Add a CI workflow"))

    md = render_markdown(store, now=NOW)

    assert "Scanned 2026-12-07 07:00 UTC" in md
    assert "| alpha | 2 | proposed |" in md
    assert "| beta | 0 | clean |" in md
    assert "### alpha" in md and "### beta" not in md  # clean repos get no detail table
    assert "| P2 | Add a CI workflow | proposed | human only |" in md
    assert "| P2 | Add a LICENSE | proposed | FORGE agents, then human approval |" in md
    assert "why: Add a LICENSE \\| needed" in md  # pipes are escaped so the table holds


def test_report_hides_closed_tasks(store):
    store.add_repo(Repo(name="alpha", path="/a", test_command="", base_branch="main"))
    task = store.propose(finding("alpha", "missing-license", "Add a LICENSE"))
    store.record(task.id, "task.rejected", {"reason": "not now"})

    md = render_markdown(store, now=NOW)

    assert "| alpha | 0 | clean |" in md
    assert "every repository is clean" in md


def test_cli_report(tmp_path, git_repo, monkeypatch, capsys):
    monkeypatch.setenv("FORGE_HOME", str(tmp_path / "home"))
    main(["repo", "add", str(git_repo)])
    main(["scout"])
    capsys.readouterr()
    assert main(["report"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("## FORGE patrol report")
    assert "### demo" in out and "Add a README" in out
