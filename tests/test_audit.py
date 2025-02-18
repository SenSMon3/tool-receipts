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


def test_verify(tmp_path):
    db, req = history(tmp_path)
    assert audit.verify(db, req) == db.get(req)
    with db.db.write() as con:
        con.execute("DELETE FROM events WHERE kind='completed'")
    with pytest.raises(ValueError, match="disagrees"):
        audit.verify(db, req)


def test_state_space(tmp_path):
    from itertools import product

    from tool_receipts.model import Uncertain

    now = [1]
    db = Ledger(tmp_path / "enumeration.db", now=lambda: now[0])
    for index, (keyed, path) in enumerate(product((True, False), product("tls", repeat=3))):
        req = Action("lab", str(index), "label", {})
        db.propose(req, keyed=keyed)
        db.decide(req, approve=True)
        for letter in path:
            lease = db.claim(req, keyed=keyed, lease_ms=1)
            if letter == "s":
                db.finish(lease, {})
                break
            if letter == "t":
                db.lost(lease)
            else:
                now[0] += 2
                if keyed:
                    continue
                with pytest.raises(Uncertain):
                    db.claim(req)
            state = audit.verify(db, req)
            if state.status == "uncertain":
                db.clear_for_retry(req, attempt=state.attempt, evidence="confirmed absent")
        assert audit.verify(db, req).attempt <= 3
