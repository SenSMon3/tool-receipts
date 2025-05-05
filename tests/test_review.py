import pytest
from tool_receipts import Action
from tool_receipts.review import card, validate_answer


def test_boolean():
    question = card(Action("shop", "a", "label", {}), True)
    answer = {"review_id": question["review_id"], "approve": "false"}
    with pytest.raises(ValueError):
        validate_answer(question, answer)
    assert validate_answer(question, answer | {"approve": False}) is False
