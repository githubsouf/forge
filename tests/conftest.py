import json
import subprocess
from pathlib import Path

import pytest

from forge.budget import Budget
from forge.llm import FakeLLM
from forge.orchestrator import Orchestrator
from forge.store import Repo, Store


def sh(cwd, *args):
    subprocess.run(args, cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "forge.db")
    yield s
    s.close()


@pytest.fixture
def git_repo(tmp_path) -> Path:
    """A tiny Python project with a TODO, no README/LICENSE/CI/tests."""
    root = tmp_path / "demo"
    root.mkdir()
    (root / "calc.py").write_text("def add(a, b):\n    # TODO: validate inputs\n    return a + b\n")
    sh(root, "git", "init", "-q", "-b", "main")
    sh(root, "git", "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
    sh(root, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "init")
    return root


def scripted_llm(verdict="approve", files=None):
    files = files if files is not None else [
        {"path": "test_calc.py", "content": "from calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"}
    ]

    def respond(system: str, prompt: str) -> str:
        if system.startswith("You are the Architect"):
            return "Here is the plan:\n```json\n" + json.dumps({
                "summary": "Add a pytest suite for calc.add",
                "steps": ["create test_calc.py"],
                "files_to_change": ["test_calc.py"],
                "files_to_read": ["calc.py"],
                "risks": [],
                "test_strategy": "pytest",
            }) + "\n```"
        if system.startswith("You are the Developer"):
            return json.dumps({"files": files, "notes": "added tests"})
        if system.startswith("You are an independent code reviewer"):
            return json.dumps({"verdict": verdict, "summary": "looks right", "issues": []})
        raise AssertionError("unexpected agent")

    return FakeLLM(respond)


@pytest.fixture
def orch_factory(tmp_path, store, git_repo):
    def make(llm=None, test_cmd="python -m pytest -q", budget=5.0):
        store.add_repo(Repo("demo", str(git_repo), test_cmd, "main"))
        return Orchestrator(store, llm or scripted_llm(), tmp_path / "home", Budget(store, budget),
                            log=lambda m: None)
    return make
