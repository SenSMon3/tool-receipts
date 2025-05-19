import pytest
from tool_receipts import Action
from tool_receipts.model import Conflict
from tool_receipts.review import card, validate_answer


def test_boolean():
    question = card(Action("shop", "a", "label", {}), True)
    answer = {"review_id": question["review_id"], "approve": "false"}
    with pytest.raises(ValueError):
        validate_answer(question, answer)
    assert validate_answer(question, answer | {"approve": False}) is False


def test_stale_decisions():
    action = Action("x", "a", "label", {"order": "first"})
    changed = Action("x", "a", "label", {"order": "second"})
    original = card(action, True)
    for question in [card(action, False), card(changed, True)]:
        with pytest.raises(Conflict):
            validate_answer(question, {"approve": True, "review_id": original["review_id"]})
