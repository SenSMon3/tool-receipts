import json
from pathlib import Path

from examples.receipt_race import run


def test_expiry_alone_and_expiry_with_a_competing_claim():
    captured = Path(__file__).resolve().parents[1] / "examples" / "receipt-race.json"
    trials = [run(False), run(True)]
    assert trials == json.loads(captured.read_text(encoding="utf8"))
    late, disputed = trials
    assert late["first_return"] == "done"
    assert disputed["first_return"] == "Stale"
    assert disputed["before_reconciliation"] == "uncertain"
    assert disputed["after_reconciliation"] == "done"
    assert all(len(item["printer_receipts"]) == 1 for item in trials)
