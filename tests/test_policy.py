import pytest

from tool_receipts import Action, Ledger, audit


@pytest.mark.parametrize("keyed", [True, False])
@pytest.mark.parametrize("loss", ["timeout", "expired"])
def test_verify_rejects_retries_from_the_wrong_receiver_policy(tmp_path, keyed, loss):
    clock = [0]
    ledger = Ledger(tmp_path / "ledger.db", now=lambda: clock[0])
    action = Action("shop", "pack-4", "label", {})
    ledger.propose(action, keyed=keyed)
    ledger.decide(action, approve=True)
    lease = ledger.claim(action, keyed=keyed, lease_ms=1)
    if loss == "timeout":
        ledger.lost(lease)
    else:
        from tool_receipts.model import Uncertain

        clock[0] += 1
        if keyed:
            ledger.claim(action, keyed=True)
        else:
            with pytest.raises(Uncertain):
                ledger.claim(action)
    assert audit.verify(ledger, action) == ledger.get(action)
    # Flipping this bit preserves both the materialized state and attempt count.
    with ledger.db.write() as db:
        db.execute("UPDATE receipts SET keyed = 1 - keyed")
    with pytest.raises(ValueError, match="receiver policy"):
        audit.verify(ledger, action)
