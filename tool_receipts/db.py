"""Short SQLite transactions, with a separate connection per operation."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path


class Database:
    def __init__(self, path, timeout=5.0, *, ledger=True):
        if str(path) in ("", ":memory:"):
            raise ValueError("use a durable file for receipts")
        self.path = Path(path).absolute()
        self.timeout = timeout
        if not ledger:
            return
        with self.write() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS receipts (
                    identity TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    keyed INTEGER NOT NULL CHECK (keyed IN (0, 1)),
                    status TEXT NOT NULL CHECK (status IN
                        ('pending','approved','rejected','running','uncertain','done')),
                    attempt INTEGER NOT NULL DEFAULT 0 CHECK (attempt >= 0),
                    expires_ms INTEGER,
                    result TEXT,
                    CHECK ((status = 'running') = (expires_ms IS NOT NULL)),
                    CHECK ((status = 'done') = (result IS NOT NULL))
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS events (
                    seq INTEGER PRIMARY KEY,
                    identity TEXT NOT NULL REFERENCES receipts(identity),
                    at_ms INTEGER NOT NULL,
                    kind TEXT NOT NULL,
                    attempt INTEGER NOT NULL,
                    detail TEXT NOT NULL DEFAULT ''
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS trace ON events(identity, seq)")
            db.execute("CREATE INDEX IF NOT EXISTS leases ON receipts(status, expires_ms)")

    @contextmanager
    def read(self):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=self.timeout)
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            yield db
        finally:
            db.close()

    @contextmanager
    def write(self):
        with self.read() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise
