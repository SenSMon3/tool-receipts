"""One checkpoint thread per logical action, independent of worker lifetimes."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.types import interrupt

from .model import Conflict
from .review import card, validate_answer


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
