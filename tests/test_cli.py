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
