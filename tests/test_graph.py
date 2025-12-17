import pytest

pytest.importorskip("langgraph.checkpoint.sqlite")

from tool_receipts import Action, Ledger, graph
from tool_receipts.model import Conflict
from tool_receipts.printer import LabelDesk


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
