"""Crash injection for the local label example. Only run in a child process."""

from __future__ import annotations

import os

from .graph import saver
from .model import Action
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
