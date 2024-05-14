"""Only transitions live under a write lock. Never call a tool here."""

from __future__ import annotations

import json
import time

from .db import Database
from .model import (
    Action,
    Busy,
    Conflict,
    Entry,
    Lease,
    NotApproved,
    Stale,
    Uncertain,
    encode,
)


def _clock_ms():
    return time.time_ns() // 1_000_000


def _entry(row):
    return Entry(
        row["identity"],
        row["fingerprint"],
        bool(row["keyed"]),
        row["status"],
        row["attempt"],
        row["expires_ms"],
        json.loads(row["result"]) if row["result"] else None,
    )


def _find(db, identity):
    row = db.execute("SELECT * FROM receipts WHERE identity=?", (identity,)).fetchone()
    if row is None:
        raise KeyError(identity)
    return _entry(row)


def _bound(db, action, keyed=None):
    old = _find(db, action.identity)
    if old.fingerprint != action.fingerprint or (keyed is not None and keyed != old.keyed):
        raise Conflict(f"request or receiver policy changed for {action.identity}")
    return old


class Ledger:
    def __init__(self, path, *, now=_clock_ms, timeout=5.0):
        self.db = Database(path, timeout)
        self._now = now

    def get(self, action: Action):
        with self.db.read() as db:
            return _bound(db, action)

    def propose(self, action: Action, *, keyed: bool = False) -> Entry:
        if type(keyed) is not bool:
            raise TypeError("keyed must be a boolean")
        with self.db.write() as db:
            added = db.execute(
                """
                INSERT INTO receipts(identity, fingerprint, keyed, status)
                VALUES (?,?,?,'pending') ON CONFLICT(identity) DO NOTHING
            """,
                (action.identity, action.fingerprint, int(keyed)),
            ).rowcount
            entry = _bound(db, action, keyed)
            if added:
                self._event(db, entry, "proposed")
            return entry

    def _event(self, db, entry, kind, detail=""):
        db.execute(
            """
            INSERT INTO events(identity,at_ms,kind,attempt,detail) VALUES (?,?,?,?,?)
        """,
            (entry.identity, self._now(), kind, entry.attempt, detail),
        )

    def events(self, action):
        with self.db.read() as db:
            _bound(db, action)
            return [
                dict(row)
                for row in db.execute(
                    "SELECT * FROM events WHERE identity=? ORDER BY seq", (action.identity,)
                )
            ]

    def decide(self, action, *, approve: bool) -> Entry:
        if type(approve) is not bool:
            raise TypeError("approve must be a boolean")
        with self.db.write() as db:
            entry = _bound(db, action)
            target = "approved" if approve else "rejected"
            if entry.status == "pending":
                db.execute(
                    "UPDATE receipts SET status=? WHERE identity=?", (target, entry.identity)
                )
                self._event(db, entry, target)
                return _find(db, entry.identity)
            if (entry.status != "rejected") == approve:
                return entry
            raise Conflict("a recorded decision cannot be reversed for this key")

    def claim(self, action, *, keyed=False, lease_ms=30000) -> Lease | Entry:
        if type(lease_ms) is not int or not 1 <= lease_ms <= 86_400_000:
            raise ValueError("lease must last between 1 ms and 24 hours")
        if type(keyed) is not bool:
            raise TypeError("keyed must be a boolean")
        with self.db.write() as db:
            entry = _bound(db, action, keyed)
            if entry.status in ("pending", "rejected"):
                raise NotApproved(entry.status)
            if entry.status == "done":
                return entry
            now = self._now()
            if entry.status == "uncertain":
                raise Uncertain(entry.identity)
            if entry.status == "running" and now < entry.expires_ms:
                raise Busy(entry.identity)
            if entry.status == "running" and not keyed:
                db.execute(
                    """
                    UPDATE receipts SET status='uncertain',expires_ms=NULL WHERE identity=?
                """,
                    (entry.identity,),
                )
                self._event(db, entry, "lease_lost")
            else:
                return self._take(db, entry, now + lease_ms)
        # Raise outside the transaction so the manual-review state is durable.
        raise Uncertain(entry.identity)

    def _take(self, db, entry, deadline):
        db.execute(
            """
            UPDATE receipts SET status='running', attempt=attempt+1, expires_ms=? WHERE identity=?
        """,
            (deadline, entry.identity),
        )
        current = _find(db, entry.identity)
        self._event(db, current, "reclaimed" if entry.status == "running" else "claimed")
        return Lease(current.identity, current.fingerprint, current.attempt)

    @staticmethod
    def _held(db, lease):
        current = _find(db, lease.identity)
        if (
            current.fingerprint != lease.fingerprint
            or current.attempt != lease.attempt
            or current.status != "running"
        ):
            raise Stale(lease.identity)
        return current

    def finish(self, lease: Lease, result: dict) -> Entry:
        if type(result) is not dict:
            raise TypeError("expected a JSON object from the tool")
        raw = encode(result)
        with self.db.write() as db:
            current = self._held(db, lease)
            return self._store(db, current, raw, "completed")

    def _store(self, db, entry, raw, kind, detail=""):
        db.execute(
            """
            UPDATE receipts SET status='done', result=?, expires_ms=NULL WHERE identity=?
        """,
            (raw, entry.identity),
        )
        self._event(db, entry, kind, detail)
        return _find(db, entry.identity)

    def lost(self, lease):
        with self.db.write() as db:
            entry = self._held(db, lease)
            new_state = "approved" if entry.keyed else "uncertain"
            db.execute(
                """
                UPDATE receipts SET status=?, expires_ms=NULL WHERE identity=?
            """,
                (new_state, entry.identity),
            )
            self._event(db, entry, "retry_allowed" if entry.keyed else "outcome_unknown")
            return _find(db, entry.identity)

    def reconcile(self, action, *, attempt: int, evidence: str, result: dict) -> Entry:
        if type(result) is not dict:
            raise TypeError("supply a confirmed JSON result")
        with self.db.write() as db:
            entry = self._manual(db, action, attempt, evidence)
            return self._store(db, entry, encode(result), "reconciled", evidence)

    @staticmethod
    def _manual(db, action, attempt, evidence):
        if (
            not isinstance(evidence, str)
            or not 1 <= len(evidence.strip()) <= 160
            or len(evidence) > 160
        ):
            raise ValueError("provide a short evidence reference")
        entry = _bound(db, action)
        if entry.status != "uncertain" or type(attempt) is not int or entry.attempt != attempt:
            raise Stale(entry.identity)
        return entry

    def clear_for_retry(self, action, *, attempt: int, evidence: str) -> Entry:
        """Use only after confirming that the old attempt cannot still take effect."""
        with self.db.write() as db:
            entry = self._manual(db, action, attempt, evidence)
            db.execute(
                "UPDATE receipts SET status='approved' WHERE identity=?", (entry.identity,)
            )
            self._event(db, entry, "confirmed_absent", evidence)
            return _find(db, entry.identity)

    def renew(self, lease, lease_ms=30000):
        if type(lease_ms) is not int or not 1 <= lease_ms <= 86_400_000:
            raise ValueError("invalid lease duration")
        with self.db.write() as db:
            entry = self._held(db, lease)
            now = self._now()
            if now >= entry.expires_ms:
                raise Stale("expired lease")
            until = max(entry.expires_ms, now + lease_ms)
            db.execute(
                "UPDATE receipts SET expires_ms=? WHERE identity=?", (until, entry.identity)
            )
            self._event(db, entry, "renewed")
            return _find(db, entry.identity)

    def attention(self, *, limit=50):
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("expected a limit between 1 and 1000")
        with self.db.read() as db:
            rows = db.execute(
                """
                SELECT identity,status,attempt,keyed,expires_ms FROM receipts
                WHERE status='uncertain' OR (status='running' AND expires_ms<=?)
                ORDER BY expires_ms, identity LIMIT ?
            """,
                (self._now(), limit),
            )
            return [dict(r) for r in rows]
