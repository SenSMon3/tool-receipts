"""One checkpoint thread per logical action, independent of worker lifetimes."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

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
):
    validate(action, receiver)

    def ask(state: State):
        return review(action, ledger, receiver, state)

    def deliver(state: State):
        if not state["approved"]:
            raise Conflict("delivery requires approval")
        entry = execute(ledger, action, receiver, lease_ms=lease_ms)
        return {"result": entry.result}

    builder = StateGraph(State)
    builder.add_node("review", ask)
    builder.add_node("deliver", deliver)
    builder.add_edge(START, "review")
    builder.add_conditional_edges("review", lambda s: "deliver" if s["approved"] else END)
    builder.add_edge("deliver", END)
    return builder.compile(checkpointer=checkpointer)
