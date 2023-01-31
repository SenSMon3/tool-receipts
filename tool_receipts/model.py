from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")


def identifier(value):
    if not isinstance(value, str) or not PART.fullmatch(value):
        raise ValueError("use a short ASCII identifier for scope, tool and action")
    return value


def _check(value, depth=0):
    if depth > 32:
        raise ValueError("JSON nesting exceeds 32 levels")
    if type(value) is dict:
        for k, v in value.items():
            if type(k) is not str:
                raise TypeError("JSON keys must be strings")
            _check(v, depth + 1)
    elif type(value) is list:
        for item in value:
            _check(item, depth + 1)
    elif type(value) not in (bool, int, float, str, type(None)):
        raise TypeError("expected plain JSON data")


def encode(obj) -> str:
    _check(obj)
    raw = json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
    if len(raw.encode("utf-8")) > 65536:
        raise ValueError("payload exceeds 64 KiB")
    return raw


@dataclass(frozen=True)
class Action:
    scope: str
    key: str
    tool: str
    _payload: str = field(repr=False)

    def __init__(self, scope: str, key: str, tool: str, arguments: dict):
        if type(arguments) is not dict:
            raise TypeError("tool arguments must be an object")
        object.__setattr__(self, "scope", identifier(scope))
        object.__setattr__(self, "key", identifier(key))
        object.__setattr__(self, "tool", identifier(tool))
        object.__setattr__(self, "_payload", encode(arguments))

    @property
    def arguments(self) -> dict:
        return json.loads(self._payload)

    @property
    def fingerprint(self) -> str:
        packed = encode([self.scope, self.key, self.tool, self.arguments])
        return hashlib.sha256(packed.encode("utf-8")).hexdigest()

    @property
    def identity(self) -> str:
        return f"{self.scope}/{self.key}"

    @property
    def receiver_key(self):
        return f"tr1/{self.tool}/{self.identity}"


class ReceiptError(RuntimeError):
    """Base class for a rejected ledger operation."""


class Conflict(ReceiptError):
    """The same key has already been used for another call or policy."""


class NotApproved(ReceiptError):
    """The tool is still awaiting a decision or was rejected."""


class Busy(ReceiptError):
    """Another worker has a live lease."""


class Uncertain(ReceiptError):
    """Check the receiving system before proceeding."""


class Stale(ReceiptError):
    """A later attempt has superseded the current one."""


@dataclass(frozen=True)
class Entry:
    identity: str
    fingerprint: str
    keyed: bool
    status: str
    attempt: int
    expires_ms: int | None
    result: dict | None


@dataclass(frozen=True)
class Lease:
    identity: str
    fingerprint: str
    attempt: int
