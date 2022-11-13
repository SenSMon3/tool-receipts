from __future__ import annotations

import re
from dataclasses import dataclass

PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}")


def identifier(value):
    if not isinstance(value, str) or not PART.fullmatch(value):
        raise ValueError("use a short ASCII identifier for scope, tool and action")
    return value


@dataclass(frozen=True)
class Action:
    scope: str
    key: str
    tool: str

    def __post_init__(self):
        for v in (self.scope, self.key, self.tool):
            identifier(v)

    @property
    def identity(self) -> str:
        return f"{self.scope}/{self.key}"
