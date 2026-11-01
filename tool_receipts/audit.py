"""Check whether a recorded history agrees with the current materialized state."""

TRANSITIONS = {
    "proposed": ({"new"}, "pending"),
    "approved": ({"pending"}, "approved"),
    "rejected": ({"pending"}, "rejected"),
    "claimed": ({"approved"}, "running"),
    "renewed": ({"running"}, "running"),
    "reclaimed": ({"running"}, "running"),
    "lease_lost": ({"running"}, "uncertain"),
    "retry_allowed": ({"running"}, "approved"),
    "outcome_unknown": ({"running"}, "uncertain"),
    "confirmed_absent": ({"uncertain"}, "approved"),
    "reconciled": ({"uncertain"}, "done"),
    "completed": ({"running"}, "done"),
}


# A retry without a lookup is safe only for a deduplicating receiver.
REQUIRES_KEY = {
    "reclaimed": True,
    "retry_allowed": True,
    "lease_lost": False,
    "outcome_unknown": False,
}


def replay(events, *, keyed=None):
    """Check transitions, plus the receiver policy when the caller knows it."""
    state = "new"
    attempt, seq = 0, 0
    for event in events:
        kind = event["kind"]
        sources, target = TRANSITIONS.get(kind, (set(), ""))
        if state not in sources or event["seq"] <= seq:
            raise ValueError(f"invalid transition {state} -> {kind}")
        if keyed is not None and REQUIRES_KEY.get(kind, keyed) != keyed:
            raise ValueError("event disagrees with receiver policy")
        attempt += int(kind in ("claimed", "reclaimed"))
        if event["attempt"] != attempt:
            raise ValueError("invalid attempt sequence")
        state, seq = target, event["seq"]
    return state, attempt


def verify(ledger, action):
    from .ledger import _bound

    with ledger.db.read() as db:
        db.execute("BEGIN")
        entry = _bound(db, action)
        rows = db.execute(
            "SELECT * FROM events WHERE identity=? ORDER BY seq", (action.identity,)
        )
        if replay(rows, keyed=entry.keyed) != (entry.status, entry.attempt):
            raise ValueError("journal disagrees with receipt")
        return entry
