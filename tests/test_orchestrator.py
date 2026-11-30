import sys

import pytest

from forge.models import Finding, Status
from tests.conftest import scripted_llm

PYTEST = f'"{sys.executable}" -m pytest -q -p no:cacheprovider'


def propose(orch):
    return orch.store.propose(Finding("demo", "missing-tests", "Add tests", "No tests", 1, ["calc.py"]))


def test_full_pipeline_reaches_reviewed_and_waits_for_human(orch_factory):
    orch = orch_factory(test_cmd=PYTEST)
    task = orch.run(propose(orch).id)
    assert task.status == Status.REVIEWED, task.reason
    assert task.branch == f"forge/{task.id}"
    assert "test_calc.py" in task.diff
    assert task.qa["passed"]


def test_reviewer_never_sees_the_plan(orch_factory):
    llm = scripted_llm()
    orch = orch_factory(llm=llm, test_cmd=PYTEST)
    orch.run(propose(orch).id)
    reviewer_prompts = [p for s, p in llm.calls if s.startswith("You are an independent code reviewer")]
    assert len(reviewer_prompts) == 1
    assert "Add a pytest suite for calc.add" not in reviewer_prompts[0]  # the architect's plan summary
    assert "<diff>" in reviewer_prompts[0]


def test_failing_tests_fail_the_task(orch_factory):
    bad = [{"path": "test_calc.py", "content": "def test_fail():\n    assert False\n"}]
    orch = orch_factory(llm=scripted_llm(files=bad), test_cmd=PYTEST)
    task = orch.run(propose(orch).id)
    assert task.status == Status.FAILED
    assert "tests failed" in task.reason


def test_reviewer_rejection_fails_the_task_and_retry_works(orch_factory):
    orch = orch_factory(llm=scripted_llm(verdict="request_changes"), test_cmd=PYTEST)
    task = orch.run(propose(orch).id)
    assert task.status == Status.FAILED
    assert "reviewer requested changes" in task.reason
    orch.llm = scripted_llm()
    orch.retry(task.id)
    assert orch.run(task.id).status == Status.REVIEWED  # worktree and branch recreated cleanly


def test_developer_cannot_write_outside_repo(orch_factory):
    evil = [{"path": "../../pwned.txt", "content": "x"}]
    orch = orch_factory(llm=scripted_llm(files=evil), test_cmd=PYTEST)
    task = orch.run(propose(orch).id)
    assert task.status == Status.FAILED
    assert "outside the repository" in task.reason


def test_budget_stops_run_without_failing_task(orch_factory):
    orch = orch_factory(budget=0.0)
    task = orch.run(propose(orch).id)
    assert task.status == Status.PROPOSED


def test_human_gate_and_publish_guard(orch_factory):
    orch = orch_factory(test_cmd=PYTEST)
    task = orch.run(propose(orch).id)
    with pytest.raises(PermissionError):
        orch.publish(task.id)  # reviewed, but no human has approved it
    assert orch.approve(task.id, by="me").status == Status.APPROVED


def test_human_only_task_is_refused_before_any_llm_call(orch_factory):
    # Regression: dogfooding on SoulFlame showed the Scout proposes "Add a CI workflow",
    # which the path guard makes impossible - it used to burn LLM calls, then fail.
    llm = scripted_llm()
    orch = orch_factory(llm=llm)
    task = orch.store.propose(Finding("demo", "missing-ci", "Add a CI workflow", "No CI", 2))
    with pytest.raises(PermissionError, match="human-only"):
        orch.run(task.id)
    assert llm.calls == []
    assert orch.store.get_task(task.id).status == Status.PROPOSED
    assert orch.reject(task.id, "will write it myself").status == Status.REJECTED


def test_run_until_planned_stops_early(orch_factory):
    orch = orch_factory()
    task = orch.run(propose(orch).id, until=Status.PLANNED)
    assert task.status == Status.PLANNED
    assert task.plan["summary"].startswith("Add a pytest suite")


def test_usage_is_recorded_per_task(orch_factory):
    orch = orch_factory(test_cmd=PYTEST)
    task = orch.run(propose(orch).id)
    agents = [e.payload["agent"] for e in orch.store.events(stream=f"task:{task.id}") if e.type == "llm.usage"]
    assert agents == ["architect", "developer", "reviewer"]
