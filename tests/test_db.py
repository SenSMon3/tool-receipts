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
