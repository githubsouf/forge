import pytest

from forge.models import Finding, Status, Task, TransitionError, can_transition


def test_happy_path_transitions_are_allowed():
    path = [Status.PROPOSED, Status.PLANNED, Status.IMPLEMENTED, Status.VERIFIED,
            Status.REVIEWED, Status.APPROVED, Status.PUBLISHED]
    for src, dst in zip(path, path[1:], strict=False):
        assert can_transition(src, dst)


@pytest.mark.parametrize("src,dst", [
    (Status.PROPOSED, Status.APPROVED),   # cannot skip the pipeline
    (Status.VERIFIED, Status.APPROVED),   # cannot skip independent review
    (Status.REVIEWED, Status.PUBLISHED),  # cannot skip the human
    (Status.PUBLISHED, Status.PROPOSED),  # terminal
    (Status.REJECTED, Status.PROPOSED),   # terminal
])
def test_forbidden_transitions(src, dst):
    assert not can_transition(src, dst)


def test_fingerprint_is_stable_and_order_independent():
    a = Finding("r", "todo", "t", "d", files=["a.py", "b.py"])
    b = Finding("r", "todo", "t", "different description", files=["b.py", "a.py"])
    assert a.fingerprint == b.fingerprint
    assert a.fingerprint != Finding("r", "todo", "other", "d").fingerprint


def test_apply_rejects_illegal_event():
    t = Task("x", "r", "k", "t", "d", 3, [])
    with pytest.raises(TransitionError):
        t.apply("task.approved", {}, "now")


def test_apply_accumulates_cost():
    t = Task("x", "r", "k", "t", "d", 3, [])
    t.apply("llm.usage", {"cost_usd": 0.25}, "now")
    t.apply("llm.usage", {"cost_usd": 0.5}, "now")
    assert t.cost_usd == pytest.approx(0.75)
