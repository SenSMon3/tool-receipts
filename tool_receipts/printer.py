"""A tiny stand-in for an external service. No printer or network connection."""

from __future__ import annotations

from .db import Database
from .model import Action, Conflict


class LabelDesk:
    tool = "label"

    def __init__(self, path, *, keyed=True):
        if type(keyed) is not bool:
            raise TypeError("keyed must be a boolean")
        self.keyed = keyed
        self.db = Database(path, ledger=False)
        with self.db.write() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS labels (
                    number INTEGER PRIMARY KEY,
                    idem_key TEXT UNIQUE,
                    fingerprint TEXT NOT NULL,
                    reference TEXT NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS requests (
                    seq INTEGER PRIMARY KEY,
                    number INTEGER REFERENCES labels(number),
                    replay INTEGER NOT NULL
                )
            """)

    def labels(self):
        with self.db.read() as db:
            return [
                row["number"] for row in db.execute("SELECT number FROM labels ORDER BY number")
            ]

    def send(self, action: Action, *, key: str | None):
        if action.tool != self.tool or key != (action.receiver_key if self.keyed else None):
            raise Conflict("unexpected tool or receiver key")
        reference = action.arguments.get("order")
        if not isinstance(reference, str) or not reference.strip():
            raise ValueError("order must be a nonempty string")
        with self.db.write() as db:
            prior = db.execute(
                "SELECT number, fingerprint FROM labels WHERE idem_key=?", (key,)
            ).fetchone()
            if prior:
                if prior["fingerprint"] != action.fingerprint:
                    raise Conflict("same receiver key, different request")
                number = prior["number"]
            else:
                number = db.execute(
                    """
                    INSERT INTO labels(idem_key, fingerprint, reference) VALUES(?,?,?)
                """,
                    (key, action.fingerprint, reference),
                ).lastrowid
            db.execute(
                "INSERT INTO requests(number,replay) VALUES(?,?)",
                (number, int(prior is not None)),
            )
        return {"label": number}

    def requests(self):
        with self.db.read() as db:
            return [dict(row) for row in db.execute("SELECT * FROM requests ORDER BY seq")]

    def find_one(self, action):
        with self.db.read() as db:
            rows = db.execute(
                "SELECT number FROM labels WHERE fingerprint=? LIMIT 2", (action.fingerprint,)
            ).fetchall()
        if len(rows) != 1:
            raise LookupError("expected exactly one matching label")
        return {"label": rows[0]["number"]}
