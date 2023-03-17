import sqlite3

import pytest
from tool_receipts.db import Database


def test_rollback(tmp_path):
    db = Database(tmp_path / "a.db")
    with db.write() as conn:
        conn.execute("CREATE TABLE notes (id INTEGER)")
    with pytest.raises(KeyboardInterrupt), db.write() as conn:
        conn.execute("INSERT INTO notes VALUES (1)")
        raise KeyboardInterrupt
    with db.read() as conn:
        assert conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 0
    with pytest.raises(ValueError):
        Database(":memory:")


@pytest.mark.parametrize("state", ["running", "done", "unknown"])
def test_schema(tmp_path, state):
    db = Database(tmp_path / "b.db")
    with pytest.raises(sqlite3.IntegrityError), db.write() as conn:
        conn.execute(
            "INSERT INTO receipts(identity,fingerprint,keyed,status) VALUES ('id','x',1,?)",
            (state,),
        )
