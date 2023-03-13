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
