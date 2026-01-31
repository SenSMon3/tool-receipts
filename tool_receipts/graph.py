"""One checkpoint thread per logical action, independent of worker lifetimes."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from .ledger import Ledger
from .model import Conflict
from .review import card, validate_answer
from .runner import execute, validate


@contextmanager
def saver(path):
    connection = sqlite3.connect(path, check_same_thread=False)
    try:
        yield SqliteSaver(connection)
    finally:
        connection.close()


class State(TypedDict, total=False):
    review_id: str
    approved: bool
    result: dict


def review(action, ledger, receiver, state):
    prompt = card(action, receiver.keyed)
    if state.get("review_id") != prompt["review_id"]:
        raise Conflict("the checkpoint describes a different action")
    current = ledger.get(action)
    if current.status == "pending":
        answer = interrupt(prompt)
        approved = validate_answer(prompt, answer)
        current = ledger.decide(action, approve=approved)
    return {"approved": current.status != "rejected"}


def build(
    action,
    ledger,
    receiver,
    checkpointer,
    *,
    lease_ms=30000,
    after_receipt=None,
):
    validate(action, receiver)

    def ask(state: State):
        return review(action, ledger, receiver, state)

    def deliver(state: State):
        if not state["approved"]:
            raise Conflict("delivery requires approval")
        entry = execute(ledger, action, receiver, lease_ms=lease_ms)
        if after_receipt is not None:
            after_receipt(entry)
        return {"result": entry.result}

    builder = StateGraph(State)
    builder.add_node("review", ask)
    builder.add_node("deliver", deliver)
    builder.add_edge(START, "review")
    builder.add_conditional_edges("review", lambda s: "deliver" if s["approved"] else END)
    builder.add_edge("deliver", END)
    return builder.compile(checkpointer=checkpointer)


class Workflow:
    """Use one coordinator per thread. Workers may race at the delivery boundary."""

    def __init__(self, action, graph, ledger, receiver):
        self.action = action
        self.graph = graph
        self.ledger = ledger
        self.receiver = receiver
        self.config = {"configurable": {"thread_id": action.identity}}

    def snapshot(self):
        return self.graph.get_state(self.config)

    def pending(self):
        return [it.value for task in self.snapshot().tasks for it in task.interrupts]

    def _invoke(self, command):
        self.graph.invoke(command, self.config, durability="sync")
        return self.snapshot()

    def start(self):
        self.ledger.propose(self.action, keyed=self.receiver.keyed)
        current = self.snapshot()
        prompt = card(self.action, self.receiver.keyed)
        if current.values:
            if current.values.get("review_id") != prompt["review_id"]:
                raise Conflict("thread is already bound to a different request")
            return current
        return self._invoke({"review_id": prompt["review_id"]})

    def reply(self, *, review_id, approve):
        prompts = self.pending()
        if len(prompts) != 1:
            raise Conflict("expected a single pending review")
        answer = {"review_id": review_id, "approve": approve}
        validate_answer(prompts[0], answer)
        return self._invoke(Command(resume=answer))

    def resume(self):
        current = self.snapshot()
        if not current.values or self.pending():
            raise Conflict("start or review this request first")
        return self._invoke(None) if current.next else current


@contextmanager
def workflow(folder, action, receiver, **options):
    from pathlib import Path

    root = Path(folder)
    root.mkdir(parents=True, exist_ok=True)
    ledger = Ledger(root / "receipts.sqlite")
    try:
        existing = ledger.get(action)
    except KeyError:
        existing = None
    if existing and existing.keyed != receiver.keyed:
        raise Conflict("receiver policy differs from the one reviewed")
    with saver(root / "graph.sqlite") as db:
        graph = build(action, ledger, receiver, db, **options)
        yield Workflow(action, graph, ledger, receiver)
