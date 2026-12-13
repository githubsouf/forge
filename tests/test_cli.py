from forge.cli import main


def test_cli_repo_scout_tasks_flow(tmp_path, git_repo, monkeypatch, capsys):
    monkeypatch.setenv("FORGE_HOME", str(tmp_path / "home"))
    assert main(["repo", "add", str(git_repo), "--test-cmd", "pytest -q"]) == 0
    assert main(["scout"]) == 0
    out = capsys.readouterr().out
    assert "new task(s)" in out and "Add a README" in out
    assert main(["scout"]) == 0
    assert "0 new task(s)" in capsys.readouterr().out  # dedupe across runs
    assert main(["tasks", "--status", "proposed"]) == 0
    assert "Add a README" in capsys.readouterr().out
    assert main(["log"]) == 0
    assert main(["budget"]) == 0


def test_cli_rejects_non_git_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("FORGE_HOME", str(tmp_path / "home"))
    assert main(["repo", "add", str(tmp_path)]) == 2


def test_cli_approve_requires_review(tmp_path, git_repo, monkeypatch, capsys):
    monkeypatch.setenv("FORGE_HOME", str(tmp_path / "home"))
    main(["repo", "add", str(git_repo)])
    capsys.readouterr()
    main(["scout"])
    task_id = capsys.readouterr().out.splitlines()[1].split()[0]
    assert main(["approve", task_id]) == 1  # proposed -> approved is not allowed
    assert "not allowed" in capsys.readouterr().err


def test_cli_sandbox_and_lessons(tmp_path, git_repo, monkeypatch, capsys):
    monkeypatch.setenv("FORGE_HOME", str(tmp_path / "home"))
    assert main(["repo", "add", str(git_repo), "--name", "demo", "--sandbox-image", "python:3.12-slim"]) == 0
    assert "sandbox=python:3.12-slim" in capsys.readouterr().out
    assert main(["repo", "sandbox", "demo", "--off"]) == 0
    assert "on the host" in capsys.readouterr().out
    assert main(["repo", "list"]) == 0
    assert "host" in capsys.readouterr().out

    assert main(["lessons"]) == 0
    assert "no lessons yet" in capsys.readouterr().out
    assert main(["lessons", "add", "demo", "Prefer small pure functions."]) == 0
    seq = int(capsys.readouterr().out.split()[0].lstrip("#"))
    assert main(["lessons", "--repo", "demo"]) == 0
    assert "Prefer small pure functions." in capsys.readouterr().out
    assert main(["lessons", "add", "nope", "x"]) == 1
    capsys.readouterr()
    assert main(["lessons", "forget", str(seq)]) == 0
    assert main(["lessons"]) == 0
    assert "no lessons yet" in capsys.readouterr().out.splitlines()[-1]

    main(["scout"])
    task_id = capsys.readouterr().out.splitlines()[1].split()[0]
    assert main(["reject", task_id, "--reason", "Docs-only tasks are not worth it here.", "--lesson"]) == 0
    assert main(["lessons"]) == 0
    assert "human   Docs-only tasks" in capsys.readouterr().out
    assert main(["show", task_id]) == 0
    assert "attempts=0" in capsys.readouterr().out
