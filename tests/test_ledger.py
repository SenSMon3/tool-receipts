import pytest
from tool_receipts import Action, Ledger
from tool_receipts.model import Conflict


@pytest.fixture
def setup(tmp_path):
    clock = [1000]
    ledger = Ledger(tmp_path / "receipts.db", now=lambda: clock[0])
    tool = Action("west", "a", "print", {"copies": 2})
    return ledger, tool, clock


def test_conflicting_payload(setup):
    db, act, _ = setup
    first = db.propose(act)
    assert first.status == "pending" and first == db.propose(act)
    for other in [
        Action("west", "a", "print", {"copies": 3}),
        Action("west", "a", "other", {}),
    ]:
        with pytest.raises(Conflict):
            db.propose(other)
    with pytest.raises(Conflict):
        db.propose(act, keyed=True)
    assert db.get(act) == first


def test_one_event_per_proposal(setup):
    db, act, _ = setup
    for _ in range(3):
        db.propose(act)
    assert [e["kind"] for e in db.events(act)] == ["proposed"]
    assert "copies" not in str(db.events(act))


def test_decide(setup):
    db, act, _ = setup
    db.propose(act)
    with pytest.raises(TypeError):
        db.decide(act, approve="no")
    a = db.decide(act, approve=True)
    assert a == db.decide(act, approve=True)
    with pytest.raises(Conflict):
        db.decide(act, approve=False)
    assert len(db.events(act)) == 2
