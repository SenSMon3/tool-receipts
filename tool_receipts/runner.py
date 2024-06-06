"""Keep I/O outside the ledger transaction."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .model import Action, Conflict


@runtime_checkable
class Receiver(Protocol):
    tool: str
    keyed: bool

    def send(self, action: Action, *, key: str | None) -> dict:
        """Return the same result on a repeated key if keyed is True."""
        ...


def validate(action, receiver):
    if not isinstance(receiver, Receiver) or receiver.tool != action.tool:
        raise Conflict("wrong receiver for this action")
    if type(receiver.keyed) is not bool:
        raise TypeError("receiver.keyed must be a boolean")
