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


def encode(obj) -> str:
    raw = json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )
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
