from dataclasses import replace

import pytest
from tool_receipts import Action, Ledger
from tool_receipts.model import Busy, Conflict, NotApproved, Stale, Uncertain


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


def ready(setup, keyed=True):
    db, act, _ = setup
    db.propose(act, keyed=keyed)
    db.decide(act, approve=True)
    return db.claim(act, keyed=keyed, lease_ms=50)


def test_preconditions(setup):
    db, act, _ = setup
    db.propose(act)
    with pytest.raises(NotApproved):
        db.claim(act)
    db.decide(act, approve=False)
    with pytest.raises(NotApproved):
        db.claim(act)


def test_live_lease(setup):
    db, act, _ = setup
    assert ready(setup).attempt == 1
    assert db.get(act).expires_ms == 1050
    with pytest.raises(Busy):
        db.claim(act, keyed=True)


def test_mismatched_lease(setup):
    db, _, _ = setup
    lease = ready(setup)
    with db.db.read() as conn:
        for bad in (replace(lease, attempt=3), replace(lease, fingerprint="different")):
            with pytest.raises(Stale):
                db._held(conn, bad)


def test_result_persisted(setup):
    db, act, _ = setup
    lease = ready(setup)
    with pytest.raises(TypeError):
        db.finish(lease, [1])
    first = db.finish(lease, {"id": "label-1"})
    assert first.result == {"id": "label-1"}
    assert Ledger(db.db.path).get(act) == first
    with pytest.raises(Stale):
        db.finish(lease, {"id": "stale"})


def test_cached(setup):
    db, act, _ = setup
    first = db.finish(ready(setup), {})
    assert db.claim(act, keyed=True) == first
    assert len(db.events(act)) == 4


@pytest.mark.parametrize("keyed", [True, False])
def test_recovery(setup, keyed):
    db, act, clock = setup
    lease = ready(setup, keyed=keyed)
    clock[0] = 1050
    if keyed:
        assert db.claim(act, keyed=True).attempt == 2
    else:
        for _ in range(2):
            with pytest.raises(Uncertain):
                db.claim(act)
        assert db.get(act).status == "uncertain"
    with pytest.raises(Stale):
        db.finish(lease, {})


def test_one_winner(setup):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    db, act, _ = setup
    db.propose(act)
    db.decide(act, approve=True)
    gate = threading.Barrier(12)

    def run(_):
        gate.wait(timeout=10)
        try:
            return db.claim(act).attempt
        except Busy:
            return 0

    with ThreadPoolExecutor(max_workers=12) as pool:
        assert sorted(pool.map(run, range(12))) == [0] * 11 + [1]
    assert len(db.events(act)) == 3


@pytest.mark.parametrize("keyed,expected", [(True, "approved"), (False, "uncertain")])
def test_timeout(setup, keyed, expected):
    db, act, _ = setup
    lease = ready(setup, keyed)
    assert db.lost(lease).status == expected
    with pytest.raises(Stale):
        db.lost(lease)
    assert db.get(act).status == expected


def test_confirmed(setup):
    db, act, _ = setup
    db.lost(ready(setup, False))
    with pytest.raises(Stale):
        db.reconcile(act, attempt=2, evidence="desk/1", result={})
    done = db.reconcile(act, attempt=1, evidence="desk/2", result={"id": 56})
    assert db.claim(act) == done
    assert db.events(act)[-1]["detail"] == "desk/2"


def test_explicit_retry(setup):
    db, act, _ = setup
    db.lost(ready(setup, False))
    with pytest.raises(ValueError):
        db.clear_for_retry(act, attempt=1, evidence=" ")
    assert db.clear_for_retry(act, attempt=1, evidence="closed/45").status == "approved"
    assert db.claim(act).attempt == 2


def test_old_reconciliation_cannot_release_new_work(setup):
    db, act, _ = setup
    db.lost(ready(setup, False))
    db.clear_for_retry(act, attempt=1, evidence="absent/1")
    db.lost(db.claim(act))
    with pytest.raises(Stale):
        db.clear_for_retry(act, attempt=1, evidence="absent/1")
    assert db.get(act).attempt == 2


def test_renew(setup):
    db, act, clock = setup
    lease = ready(setup)
    assert db.renew(lease, 3).expires_ms == 1050
    clock[0] += 30
    assert db.renew(lease, 100).expires_ms == 1130
    clock[0] = 1130
    with pytest.raises(Stale):
        db.renew(lease)


def test_atomic_journal(setup, monkeypatch):
    db, act, _ = setup
    db.propose(act)
    db.decide(act, approve=True)

    def fail(*args):
        raise OSError("disk full")

    monkeypatch.setattr(db, "_event", fail)
    with pytest.raises(OSError):
        db.claim(act)
    assert db.get(act).status == "approved"
    assert len(db.events(act)) == 2


def test_late_reply(setup):
    db, act, clock = setup
    old = ready(setup)
    clock[0] += 250
    new = db.claim(act, keyed=True)
    db.finish(new, {"result": "winner"})
    with pytest.raises(Stale):
        db.finish(old, {"result": "old"})
    assert db.get(act).result == {"result": "winner"}


def test_tenants(setup):
    db, act, _ = setup
    other = Action("east", "a", "print", {"copies": 2})
    db.propose(other)
    db.finish(ready(setup), {})
    assert db.get(other).status == "pending"
    assert db.get(act).status == "done"


def test_attention(setup):
    db, act, clock = setup
    ready(setup)
    assert db.attention() == []
    clock[0] += 99
    assert db.attention()[0]["identity"] == act.identity
    assert "result" not in db.attention()[0]
    with pytest.raises(ValueError):
        db.attention(limit=0)
