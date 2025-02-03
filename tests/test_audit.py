import pytest
from tool_receipts import Action, Ledger, audit


def history(tmp_path):
    db = Ledger(tmp_path / "audit.db")
    req = Action("a", "label", "label", {})
    db.propose(req, keyed=True)
    db.decide(req, approve=True)
    db.lost(db.claim(req, keyed=True))
    db.finish(db.claim(req, keyed=True), {"ok": True})
    return db, req


def test_replay(tmp_path):
    db, req = history(tmp_path)
    events = db.events(req)
    assert audit.replay(events) == ("done", 2)
    for i in range(len(events) - 1):
        with pytest.raises(ValueError):
            audit.replay(events[:i] + events[i + 1 :])
