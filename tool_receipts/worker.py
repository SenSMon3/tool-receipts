"""Crash injection for the local label example. Only run in a child process."""

from __future__ import annotations

import os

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
