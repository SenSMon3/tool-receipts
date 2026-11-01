import json
import sqlite3
from contextlib import closing

import pytest

from tool_receipts import Action, Ledger
from tool_receipts.doctor import inspect_ledger, main


def start(ledger, key, keyed=False):
    action = Action("private-shop", key, "label", {"address": "private-address"})
    ledger.propose(action, keyed=keyed)
    ledger.decide(action, approve=True)
    return action, ledger.claim(action, keyed=keyed, lease_ms=5)


def test_watchlist_is_not_corruption_and_never_retries(tmp_path, capsys):
    path = tmp_path / "job #1 %20.sqlite"
    ledger = Ledger(path, now=lambda: 10)
    pending, lease = start(ledger, "uncertain")
    ledger.lost(lease)
    start(ledger, "expired", True)
    action, lease = start(ledger, "done")
    ledger.lost(lease)
    ledger.reconcile(
        action, attempt=1, evidence="private-note", result={"id": "private-id"}
    )
    before = path.read_bytes()
    assert inspect_ledger(path, now_ms=14)["expired_leases"] == 0
    expected = {
        "receipts": 3,
        "invalid_histories": 0,
        "orphan_events": 0,
        "uncertain": 1,
        "expired_leases": 1,
    }
    assert inspect_ledger(path, now_ms=15) == expected
    assert main([str(path)]) == 0
    output = capsys.readouterr()
    assert json.loads(output.out) == expected
    assert "private" not in output.out and not output.err
    assert path.read_bytes() == before
    assert ledger.get(pending).status == "uncertain"


def test_broken_histories_do_not_hide_later_rows(tmp_path, capsys):
    path = tmp_path / "ledger.db"
    ledger = Ledger(path)
    _, lease = start(ledger, "policy", True)
    ledger.lost(lease)
    start(ledger, "truncated")
    start(ledger, "bad-date")
    start(ledger, "good")
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA foreign_keys=OFF")
        db.execute("UPDATE receipts SET keyed=0 WHERE identity='private-shop/policy'")
        db.execute("DELETE FROM events WHERE identity='private-shop/truncated'")
        db.execute(
            "UPDATE receipts SET expires_ms='later' WHERE identity='private-shop/bad-date'"
        )
        db.execute("""
            INSERT INTO events (identity, at_ms, kind, attempt, detail)
            VALUES ('private-orphan', 0, 'proposed', 0, 'private-note')
        """)
        db.commit()
    assert main([str(path)]) == 1
    output = capsys.readouterr()
    assert "private" not in output.out and not output.err
    report = json.loads(output.out)
    assert report["receipts"] == 4
    assert report["invalid_histories"] == 3
    assert report["orphan_events"] == 1


@pytest.mark.parametrize("contents", [None, b"not a database", b""])
def test_wrong_path_or_schema_creates_nothing(tmp_path, contents, capsys):
    path = tmp_path / "private.sqlite"
    if contents is not None:
        path.write_bytes(contents)
    assert main([str(path)]) == 2
    output = capsys.readouterr()
    assert not output.out and "private" not in output.err
    if contents is None:
        assert not path.exists()
    else:
        assert path.read_bytes() == contents


def test_concurrent_commit_does_not_change_audit_snapshot(tmp_path, monkeypatch):
    from tool_receipts import doctor

    path = tmp_path / "ledger.db"
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
    ledger = Ledger(path, now=lambda: 10)
    leases = [start(ledger, str(i))[1] for i in range(2)]
    original = doctor.replay

    def finish_during_audit(rows, **kwargs):
        if leases:
            for lease in leases:
                ledger.finish(lease, {"label": "printed"})
            leases.clear()
        return original(rows, **kwargs)

    monkeypatch.setattr(doctor, "replay", finish_during_audit)
    first = inspect_ledger(path, now_ms=15)
    assert first["invalid_histories"] == 0 and first["expired_leases"] == 2
    second = inspect_ledger(path, now_ms=15)
    assert second["invalid_histories"] == second["expired_leases"] == 0
