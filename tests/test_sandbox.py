"""QA gate sandbox: Docker with no network, secrets scrubbed on the host, fail closed."""

import shutil
import subprocess
import sys

import pytest

from forge.gates import qa
from forge.models import Finding, Status
from forge.store import Repo


def linux_docker() -> bool:
    """A running Docker engine that runs Linux containers (Docker Desktop counts; GitHub's Windows runners do not)."""
    if shutil.which("docker") is None:
        return False
    info = subprocess.run(["docker", "info", "--format", "{{.OSType}}"], capture_output=True, text=True)
    return info.returncode == 0 and info.stdout.strip() == "linux"


def test_docker_command_locks_the_container_down(tmp_path):
    argv = qa.docker_command(tmp_path, "pytest -q", "python:3.12-slim", "forge-qa-x")
    joined = " ".join(argv)
    assert argv[:3] == ["docker", "run", "--rm"]
    assert "--network none" in joined
    assert "--cap-drop ALL" in joined and "no-new-privileges" in joined
    assert "--memory 2g" in joined and "--pids-limit 512" in joined
    assert f"type=bind,source={tmp_path.resolve()},target=/work" in joined
    assert argv[-4:] == ["python:3.12-slim", "sh", "-c", "pytest -q"]
    assert "--env" in argv and "HOME=/tmp" in argv  # nothing from the host environment


def test_host_mode_strips_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret")
    monkeypatch.setenv("GH_TOKEN", "ghp-secret")
    monkeypatch.setenv("FORGE_HARMLESS", "visible")
    probe = (f'"{sys.executable}" -c "import os; '
             "print(os.environ.get('ANTHROPIC_API_KEY'), os.environ.get('GH_TOKEN'), os.environ.get('FORGE_HARMLESS'))\"")
    result = qa.run_tests(tmp_path, probe)
    assert result["passed"] and result["sandbox"] == "host"
    assert "None None visible" in result["output_tail"]


def test_configured_sandbox_without_docker_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(qa.shutil, "which", lambda _: None)
    result = qa.run_tests(tmp_path, "echo would-run-on-host", sandbox_image="python:3.12-slim")
    assert not result["passed"] and result["sandbox_error"]
    assert "would-run-on-host" not in result["output_tail"]


def test_sandbox_error_fails_the_task_without_a_revision(orch_factory, monkeypatch):
    from tests.test_repair_and_lessons import GOOD, sequenced_llm

    monkeypatch.setattr(qa.shutil, "which", lambda _: None)
    llm = sequenced_llm([GOOD])
    orch = orch_factory(llm=llm, test_cmd="pytest -q")
    orch.store.update_repo("demo", sandbox_image="python:3.12-slim")
    task = orch.store.propose(Finding("demo", "missing-tests", "Add tests", "No tests", 1, ["calc.py"]))
    task = orch.run(task.id)
    assert task.status == Status.FAILED and task.reason.startswith("sandbox unavailable")
    assert sum(s.startswith("You are the Developer") for s, _ in llm.calls) == 1  # no pointless retry


def test_repo_sandbox_setting_is_an_event(store):
    store.add_repo(Repo("a", "/a", "pytest", "main"))
    assert store.repos()["a"].sandbox_image == ""
    store.update_repo("a", sandbox_image="img:1")
    assert store.repos()["a"].sandbox_image == "img:1"
    store.update_repo("a", sandbox_image="")
    assert store.repos()["a"].sandbox_image == ""
    with pytest.raises(KeyError):
        store.update_repo("missing", sandbox_image="x")


@pytest.mark.skipif(not linux_docker(), reason="needs a running Docker engine with Linux containers")
def test_real_container_runs_tests_and_has_no_network(tmp_path):
    (tmp_path / "ok.sh").write_bytes(b"echo inside; test -w /work\n")  # LF: the shell runs in Linux
    ok = qa.run_tests(tmp_path, "sh ok.sh", sandbox_image="alpine:3.20")
    assert ok["passed"], ok["output_tail"]
    assert "inside" in ok["output_tail"] and ok["sandbox"] == "docker:alpine:3.20"
    net = qa.run_tests(tmp_path, "wget -q -T 3 -O- http://1.1.1.1 && echo LEAKED", sandbox_image="alpine:3.20")
    assert not net["passed"] and "LEAKED" not in net["output_tail"]
