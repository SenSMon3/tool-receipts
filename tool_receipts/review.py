"""Build structured approvals for an authenticated caller."""

import hashlib

from .model import Conflict, encode


def card(action, keyed):
    binding = encode([action.fingerprint, keyed])
    return {
        "identity": action.identity,
        "tool": action.tool,
        "arguments": action.arguments,
        "keyed": keyed,
        "review_id": hashlib.sha256(binding.encode()).hexdigest(),
    }


def validate_answer(question, answer):
    if not isinstance(answer, dict) or answer.get("review_id") != question["review_id"]:
        raise Conflict("the answer is for a different request")
    if type(answer.get("approve")) is not bool:
        raise ValueError("expected an explicit boolean decision")
    return answer["approve"]
