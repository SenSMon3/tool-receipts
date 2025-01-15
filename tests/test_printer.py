from concurrent.futures import ThreadPoolExecutor

import pytest
from tool_receipts import Action, Ledger, execute
from tool_receipts.model import Conflict, Uncertain
from tool_receipts.printer import LabelDesk


def request(order="272"):
    return Action("dispatch", "run-271", "label", {"order": order})


def test_independent_store(tmp_path):
    assert LabelDesk(tmp_path / "desk.db").labels() == []


def test_same_result(tmp_path):
    desk = LabelDesk(tmp_path / "desk.db")
    req = request()
    for _ in range(2):
        assert desk.send(req, key=req.receiver_key) == {"label": 1}
    with pytest.raises(Conflict):
        desk.send(request("502"), key=req.receiver_key)
    assert desk.labels() == [1]


def test_without_key(tmp_path):
    desk = LabelDesk(tmp_path / "desk.db", keyed=False)
    for _ in range(2):
        desk.send(request(), key=None)
    assert desk.labels() == [1, 2]


def test_receiving_end(tmp_path):
    desk = LabelDesk(tmp_path / "desk.db")
    for _ in range(3):
        desk.send(request(), key=request().receiver_key)
    assert [r["replay"] for r in desk.requests()] == [0, 1, 1]


def test_duplicate_race(tmp_path):
    desk = LabelDesk(tmp_path / "desk.db")
    with ThreadPoolExecutor(8) as pool:
        results = list(
            pool.map(lambda _: desk.send(request(), key=request().receiver_key), range(24))
        )
    assert results == [{"label": 1}] * 24
    assert len(desk.requests()) == 24
    assert desk.labels() == [1]


def test_lookup(tmp_path):
    desk = LabelDesk(tmp_path / "desk.db", keyed=False)
    with pytest.raises(LookupError):
        desk.find_one(request())
    desk.send(request(), key=None)
    assert desk.find_one(request()) == {"label": 1}
    desk.send(request(), key=None)
    with pytest.raises(LookupError):
        desk.find_one(request())


@pytest.mark.parametrize("keyed", [True, False])
def test_after_commit(tmp_path, keyed):
    desk = LabelDesk(tmp_path / "desk.db", keyed=keyed)
    original = desk.send
    db = Ledger(tmp_path / "ledger.db")
    req = request()
    db.propose(req, keyed=keyed)
    db.decide(req, approve=True)

    def lose_reply(*args, **kwargs):
        original(*args, **kwargs)
        raise TimeoutError("lost after commit")

    desk.send = lose_reply
    with pytest.raises(TimeoutError):
        execute(db, req, desk)
    desk.send = original
    if not keyed:
        with pytest.raises(Uncertain):
            execute(db, req, desk)
        db.reconcile(req, attempt=1, evidence="manual lookup", result=desk.find_one(req))
    assert execute(db, req, desk).result == {"label": 1}
    assert len(desk.requests()) == (2 if keyed else 1)
    assert desk.labels() == [1]
