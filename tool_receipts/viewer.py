"""Build a local recovery report from run data. No checkpoint files are embedded."""

import json


def payload(runs):
    if set(runs) != {"keyed", "manual", "saved", "control"}:
        raise ValueError("missing recovery case")
    for case, items in runs.items():
        phases = ["interrupt", "recover"] + (["confirm"] if case == "manual" else [])
        if [row["phase"] for row in items] != phases:
            raise ValueError("missing or out-of-order observation")
    return json.dumps(runs, separators=(",", ":"), allow_nan=False).replace("<", r"\u003c")
