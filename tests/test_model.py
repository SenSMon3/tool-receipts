import pytest
from tool_receipts import Action


def action(scope="shop", key="order-27", tool="label", **kwargs):
    return Action(scope, key, tool, kwargs)


def test_scope():
    assert action().identity == "shop/order-27"
    assert action() != action(scope="us")
    for bad in ["", "/test", "x\n", "a" * 81, None, "../../a"]:
        with pytest.raises(ValueError):
            action(key=bad)


def test_frozen():
    draft = {"stops": [2, 1], "lane": "north"}
    request = action(body=draft)
    digest = request.fingerprint
    draft["stops"].reverse()
    request.arguments.clear()
    assert request.fingerprint == action(body={"lane": "north", "stops": [2, 1]}).fingerprint
    assert request.fingerprint == digest != action(body=draft).fingerprint
    assert action(tool="pickup").fingerprint != action().fingerprint


def test_reject_lossy_encoding():
    for value in [{3: 5}, (1,), float("inf"), float("nan"), {2}, b"obj"]:
        with pytest.raises((TypeError, ValueError)):
            action(payload=value)


def test_bound():
    with pytest.raises(ValueError, match="64 KiB"):
        action(payload="é" * 34000)
    cycle = []
    cycle.append(cycle)
    with pytest.raises(ValueError, match="nesting"):
        action(payload=cycle)
