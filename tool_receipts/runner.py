"""Keep I/O outside the ledger transaction."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .ledger import Ledger
from .model import Action, Conflict, Entry, Stale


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


def execute(ledger: Ledger, action: Action, receiver: Receiver, *, lease_ms=30000) -> Entry:
    validate(action, receiver)
    keyed = receiver.keyed
    lease = ledger.claim(action, keyed=keyed, lease_ms=lease_ms)
    if isinstance(lease, Entry):
        return lease
    try:
        result = receiver.send(action, key=action.receiver_key if keyed else None)
        return ledger.finish(lease, result)
    except Stale:
        raise
    except Exception:
        try:
            ledger.lost(lease)
        except Stale:
            pass
        raise
