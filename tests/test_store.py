import pytest

from forge.models import Finding, Status, TransitionError
from forge.store import Repo, Store


def test_propose_dedupes(store):
    f = Finding("demo", "todo", "Fix it", "desc")
    assert store.propose(f) is not None
    assert store.propose(f) is None
    assert len(store.tasks()) == 1


def test_state_is_rebuilt_from_events(tmp_path):
    db = tmp_path / "f.db"
    s = Store(db)
    t = s.propose(Finding("demo", "todo", "Fix it", "desc"))
    s.record(t.id, "task.planned", {"plan": {"summary": "p"}})
    s.close()

    reopened = Store(db)  # nothing cached: everything comes from replaying events
    task = reopened.get_task(t.id)
    assert task.status == Status.PLANNED
    assert task.plan == {"summary": "p"}
    reopened.close()


def test_record_refuses_illegal_transition(store):
    t = store.propose(Finding("demo", "todo", "Fix it", "desc"))
    with pytest.raises(TransitionError):
        store.record(t.id, "task.approved")


def test_find_task_by_prefix(store):
    t = store.propose(Finding("demo", "todo", "Fix it", "desc"))
    assert store.find_task(t.id[:4]).id == t.id
    with pytest.raises(KeyError):
        store.find_task("zzzz")


def test_repos_projection(store):
    store.add_repo(Repo("a", "/a", "pytest", "main"))
    store.add_repo(Repo("a", "/a2", "pytest -q", "main"))  # re-add overrides
    assert store.repos()["a"].path == "/a2"


def test_events_are_append_only(store):
    t = store.propose(Finding("demo", "todo", "Fix it", "desc"))
    store.record(t.id, "task.failed", {"reason": "x"})
    store.record(t.id, "task.retried")
    types = [e.type for e in store.events(stream=f"task:{t.id}")]
    assert types == ["task.proposed", "task.failed", "task.retried"]
    assert store.get_task(t.id).reason is None
