from tool_receipts import Action
from tool_receipts.printer import LabelDesk


def request(order="272"):
    return Action("dispatch", "run-271", "label", {"order": order})


def test_independent_store(tmp_path):
    assert LabelDesk(tmp_path / "desk.db").labels() == []
