import pytest

pytest.importorskip("langgraph.checkpoint.sqlite")

from tool_receipts import Action, Ledger, graph
from tool_receipts.model import Conflict
from tool_receipts.printer import LabelDesk
from tool_receipts.review import card


def test_connection(tmp_path):
    with graph.saver(tmp_path / "graph.sqlite") as checkpoints:
        assert checkpoints.get_tuple({"configurable": {"thread_id": "missing"}}) is None


def test_wrong_review(tmp_path):
    ledger = Ledger(tmp_path / "ledger.sqlite")
    desk = LabelDesk(tmp_path / "label.sqlite")
    req = Action("desk", "op", "label", {"order": "14"})
    ledger.propose(req, keyed=True)
    with pytest.raises(Conflict):
        graph.review(req, ledger, desk, {"review_id": "wrong"})


def example(tmp_path):
    return Action("desk", "order-1", "label", {"order": "14"}), LabelDesk(
        tmp_path / "label.sqlite"
    )


def test_interrupt(tmp_path):
    ledger = Ledger(tmp_path / "ledger.sqlite")
    req, desk = example(tmp_path)
    ledger.propose(req, keyed=True)
    with graph.saver(tmp_path / "graph.sqlite") as db:
        g = graph.build(req, ledger, desk, db)
        out = g.invoke(
            {"review_id": card(req, True)["review_id"]},
            {"configurable": {"thread_id": req.identity}},
        )
    assert out["__interrupt__"][0].value == card(req, True)
    assert desk.labels() == []


def test_lifecycle(tmp_path):
    req, desk = example(tmp_path)
    with graph.saver(tmp_path / "graph.sqlite") as db:
        ledger = Ledger(tmp_path / "ledger.sqlite")
        wf = graph.Workflow(req, graph.build(req, ledger, desk, db), ledger, desk)
        wf.start()
        assert wf.pending() == [card(req, True)]
        with pytest.raises(Conflict):
            wf.resume()
        wf.reply(review_id=wf.pending()[0]["review_id"], approve=True)
        assert wf.resume().values["result"] == {"label": 1}
        assert desk.labels() == [1]


@pytest.mark.parametrize("allow", [True, False])
def test_reopen(tmp_path, allow):
    req, desk = example(tmp_path)
    with graph.workflow(tmp_path, req, desk) as wf:
        wf.start()
        ticket = wf.pending()[0]["review_id"]
    with graph.workflow(tmp_path, req, desk) as wf:
        assert wf.pending()
        wf.reply(review_id=ticket, approve=allow)
    with graph.workflow(tmp_path, req, desk) as wf:
        assert not wf.start().next
        assert wf.resume().values["approved"] is allow
        assert len(desk.labels()) == int(allow)
        with pytest.raises(Conflict):
            wf.reply(review_id=ticket, approve=allow)


def test_still_waiting(tmp_path):
    req, desk = example(tmp_path)
    with graph.workflow(tmp_path, req, desk) as wf:
        wf.start()
        with pytest.raises(Conflict):
            wf.reply(review_id="stale", approve=True)
        with pytest.raises(ValueError):
            wf.reply(review_id=wf.pending()[0]["review_id"], approve="yes")
        assert wf.pending() and not desk.labels()


def test_change(tmp_path):
    req, desk = example(tmp_path)
    with graph.workflow(tmp_path, req, desk) as wf:
        wf.start()
    other = Action(req.scope, req.key, req.tool, {"order": "other"})
    with pytest.raises(Conflict), graph.workflow(tmp_path, other, desk):
        pass
    assert not desk.labels()


def test_approval_in_ledger(tmp_path):
    req, desk = example(tmp_path)
    with graph.workflow(tmp_path, req, desk) as wf:
        wf.start()
        wf.ledger.decide(req, approve=True)
        assert graph.review(req, wf.ledger, desk, wf.snapshot().values) == {"approved": True}
    assert not desk.labels()


def test_change_policy(tmp_path):
    req, desk = example(tmp_path)
    with graph.workflow(tmp_path, req, desk) as wf:
        wf.start()
    with (
        pytest.raises(Conflict),
        graph.workflow(tmp_path, req, LabelDesk(desk.db.path, keyed=False)),
    ):
        pass


def test_saved_result(tmp_path):
    req, desk = example(tmp_path)

    def stop(entry):
        raise RuntimeError("after receipt")

    with graph.workflow(tmp_path, req, desk, after_receipt=stop) as wf:
        wf.start()
        with pytest.raises(RuntimeError, match="after receipt"):
            wf.reply(review_id=wf.pending()[0]["review_id"], approve=True)
        assert wf.snapshot().next == ("deliver",)
        assert wf.ledger.get(req).status == "done"
    with graph.workflow(tmp_path, req, desk) as wf:
        assert wf.resume().values["result"] == {"label": 1}
    assert len(desk.requests()) == 1
