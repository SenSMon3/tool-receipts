"""Crash injection for the local label example. Only run in a child process."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from .graph import saver, workflow
from .model import Action, Busy, Uncertain
from .printer import LabelDesk


def request():
    return Action("warehouse", "pack-17", "label", {"order": "A104"})


class StopAfterDelivery(LabelDesk):
    def send(self, action, *, key):
        super().send(action, key=key)
        os._exit(86)  # The receiver committed. Nothing has returned to the caller.


def stop_after_save(entry):
    os._exit(87)


def control(folder, desk, first):
    from langgraph.graph import END, START, StateGraph

    def deliver(state):
        return desk.send(request(), key=None)

    with saver(folder / "graph.sqlite") as db:
        builder = StateGraph(dict)
        builder.add_node("print", deliver)
        builder.add_edge(START, "print")
        builder.add_edge("print", END)
        graph = builder.compile(checkpointer=db)
        cfg = {"configurable": {"thread_id": request().identity}}
        graph.invoke({"order": "A104"} if first else None, cfg, durability="sync")


def work(folder: Path, case: str, phase: str):
    first = phase == "interrupt"
    cls = StopAfterDelivery if first and case != "saved" else LabelDesk
    desk = cls(folder / "receiver.sqlite", keyed=case == "keyed")
    if case == "control":
        control(folder, desk, first)
        return 0
    hook = stop_after_save if first and case == "saved" else None
    req = request()
    with workflow(folder, req, desk, lease_ms=100, after_receipt=hook) as flow:
        if first:
            flow.start()
            flow.reply(review_id=flow.pending()[0]["review_id"], approve=True)
            raise RuntimeError("worker did not stop at the expected boundary")
        if phase == "confirm":
            current = flow.ledger.get(req)
            receipt = desk.find_one(req)
            flow.ledger.reconcile(
                req,
                attempt=current.attempt,
                result=receipt,
                evidence=f"desk/label-{receipt['label']}",
            )
        deadline = time.monotonic() + 5
        while True:
            try:
                snapshot = flow.resume()
                if snapshot.next or not snapshot.values.get("result"):
                    raise RuntimeError("restored workflow did not finish")
                return 0
            except Busy:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.03)
            except Uncertain:
                return 12


if __name__ == "__main__":
    folder, case, phase = sys.argv[1:]
    if case not in {"control", "keyed", "manual", "saved"} or phase not in {
        "interrupt",
        "recover",
        "confirm",
    }:
        raise SystemExit("invalid demo arguments")
    raise SystemExit(work(Path(folder), case, phase))
