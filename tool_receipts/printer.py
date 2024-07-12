"""A tiny stand-in for an external service. No printer or network connection."""

from __future__ import annotations

from .db import Database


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

    def labels(self):
        with self.db.read() as db:
            return [
                row["number"] for row in db.execute("SELECT number FROM labels ORDER BY number")
            ]
