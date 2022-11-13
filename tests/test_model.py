import pytest
from tool_receipts import Action


def action(scope="shop", key="order-27", tool="label", **kwargs):
    return Action(scope, key, tool)


def test_scope():
    assert action().identity == "shop/order-27"
    assert action() != action(scope="us")
    for bad in ["", "/test", "x\n", "a" * 81, None, "../../a"]:
        with pytest.raises(ValueError):
            action(key=bad)
