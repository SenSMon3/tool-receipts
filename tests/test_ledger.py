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
