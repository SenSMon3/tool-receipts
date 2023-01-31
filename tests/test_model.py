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


def test_receiving_service_needs_a_stable_key():
    assert action(value=1).receiver_key == action(value=2).receiver_key
    assert action(tool="pickup").receiver_key == "tr1/pickup/shop/order-27"


def test_catch_family():
    from tool_receipts import model

    for error in (model.Busy, model.Conflict, model.NotApproved, model.Stale, model.Uncertain):
        assert issubclass(error, model.ReceiptError)


def test_lease():
    from tool_receipts.model import Lease

    lease = Lease("shop/x", "example", 1)
    with pytest.raises(AttributeError):
        lease.attempt = 2
