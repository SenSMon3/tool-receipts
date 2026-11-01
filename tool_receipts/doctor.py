"""Check receipt histories without opening a graph, writing to the ledger or calling a tool."""

import argparse
import json
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

from .audit import replay


def inspect_ledger(path, *, now_ms=None):
    """Read one SQLite snapshot. Report counts only, even for malformed histories."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        orphans = db.execute("""
            SELECT count(*) FROM events AS e
            WHERE NOT EXISTS (SELECT 1 FROM receipts AS r WHERE r.identity = e.identity)
        """).fetchone()[0]
        if now_ms is None:
            now_ms = time.time_ns() // 1_000_000
        checked = invalid = uncertain = expired = 0
        # Each history is streamed through the (identity, seq) index. Avoid selecting
        # tool replies, approval evidence or action payloads even on the error path.
        for row in db.execute(
            "SELECT identity, keyed, status, attempt, expires_ms FROM receipts"
        ):
            checked += 1
            deadline = row["expires_ms"]
            if (
                not isinstance(row["identity"], str)
                or row["keyed"] not in (0, 1)
                or (row["status"] == "running" and not isinstance(deadline, int))
                or (row["status"] != "running" and deadline is not None)
            ):
                invalid += 1
                continue
            history = db.execute(
                "SELECT seq, kind, attempt FROM events WHERE identity=? ORDER BY seq",
                (row["identity"],),
            )
            try:
                state = replay(history, keyed=bool(row["keyed"]))
            except ValueError:
                invalid += 1
                continue
            if state != (row["status"], row["attempt"]):
                invalid += 1
            elif row["status"] == "uncertain":
                uncertain += 1
            elif row["status"] == "running" and deadline <= now_ms:
                expired += 1
        return {
            "receipts": checked,
            "invalid_histories": invalid,
            "orphan_events": orphans,
            "uncertain": uncertain,
            "expired_leases": expired,
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path, help="path to an existing receipts.sqlite")
    args = parser.parse_args(argv)
    try:
        report = inspect_ledger(args.ledger)
    except (OSError, sqlite3.Error, ValueError):
        print(
            "Cannot read the receipt ledger. Check the file and schema.",
            file=sys.stderr,
        )
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(bool(report["invalid_histories"] or report["orphan_events"]))


if __name__ == "__main__":
    raise SystemExit(main())
