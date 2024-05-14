"""Keep I/O outside the ledger transaction."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .model import Action


@runtime_checkable
class Receiver(Protocol):
    tool: str
    keyed: bool

    def send(self, action: Action, *, key: str | None) -> dict:
        """Return the same result on a repeated key if keyed is True."""
        ...
