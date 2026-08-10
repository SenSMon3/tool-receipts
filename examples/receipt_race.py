"""Compare late printer receipts with and without a competing claim. No hardware needed."""

import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

from tool_receipts import Action, Ledger, execute
from tool_receipts.model import Busy, Stale, Uncertain


class Printer:
    tool = "print"
    keyed = False

    def __init__(self):
        self.receipts = []
        self.printed = Event()
        self.release = Event()

    def send(self, action, *, key):
        assert key is None
        row = {"number": len(self.receipts) + 1, "item": action.key}
        self.receipts.append(row)
        self.printed.set()
        if not self.release.wait(5):
            raise TimeoutError("test gate did not open")
        return row


def run(second_claim):
    # The clock is controlled. Both ledger connections use the same disk database.
    tick = 0
    with (
        tempfile.TemporaryDirectory() as folder,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        path = Path(folder) / "receipts.db"
        ledger = Ledger(path, now=lambda: tick)
        observer = Ledger(path, now=lambda: tick)
        printer = Printer()
        action = Action("shop", "A104", "print", {"copies": 1})
        ledger.propose(action, keyed=False)
        ledger.decide(action, approve=True)
        slow = pool.submit(execute, ledger, action, printer, lease_ms=100)
        try:
            if not printer.printed.wait(3):
                raise TimeoutError("the printer never accepted the label")
            tick = 101
            if second_claim:
                try:
                    observer.claim(action, keyed=False, lease_ms=100)
                except Uncertain:
                    decision = "Uncertain"
                except Busy:
                    decision = "Busy"
                else:
                    raise AssertionError("a second send must never be granted")
            else:
                decision = "no second claim"
        finally:
            printer.release.set()
        try:
            result = slow.result(timeout=5).status
        except Stale:
            result = "Stale"
        state = observer.get(action)
        row = {
            "second_claim": decision,
            "first_return": result,
            "printer_receipts": printer.receipts,
            "before_reconciliation": state.status,
        }
        if state.status == "uncertain":
            observer.reconcile(
                action, attempt=1, evidence="printer log #1", result=printer.receipts[0]
            )
        row.update(
            after_reconciliation=ledger.get(action).status, events=ledger.events(action)
        )
        assert len(printer.receipts) == 1 and row["after_reconciliation"] == "done"
        return row


if __name__ == "__main__":
    trials = [run(False), run(True)]
    assert [r["before_reconciliation"] for r in trials] == ["done", "uncertain"]
    assert [r["first_return"] for r in trials] == ["done", "Stale"]
    print(json.dumps(trials, indent=2))
