"""Run crash cases in separate processes. All effects stay in the supplied directory."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from .audit import verify
from .ledger import Ledger
from .printer import LabelDesk
from .worker import request


def launch(folder, case, phase):
    env = {**os.environ, "LANGSMITH_TRACING": "false", "LANGCHAIN_TRACING_V2": "false"}
    command = [sys.executable, "-m", "tool_receipts.worker", str(folder), case, phase]
    code = subprocess.run(command, timeout=75, env=env).returncode
    expected = 0
    if phase == "interrupt":
        expected = 87 if case == "saved" else 86
    if phase == "recover" and case == "manual":
        expected = 12
    if code != expected:
        raise RuntimeError(f"{case} / {phase} exited with {code} (expected {expected})")
    return code


def snapshot(folder, case, phase, code):
    desk = LabelDesk(folder / "receiver.sqlite", keyed=case == "keyed")
    row = {
        "phase": phase,
        "exit": code,
        "requests": len(desk.requests()),
        "labels": desk.labels(),
        "status": "unguarded",
        "events": [],
    }
    if case != "control":
        ledger = Ledger(folder / "receipts.sqlite")
        entry = verify(ledger, request())
        row["events"] = [event["kind"] for event in ledger.events(request())]
        row["status"] = entry.status
    return row


def experiment(root, case):
    folder = Path(root) / case
    folder.mkdir()
    phases = ["interrupt", "recover"]
    if case == "manual":
        phases.append("confirm")
    log = []
    for phase in phases:
        code = launch(folder, case, phase)
        log.append(snapshot(folder, case, phase, code))
    if log[0]["labels"] != [1] or log[0]["requests"] != 1:
        raise RuntimeError("the crash did not happen after a single effect")
    end = log[-1]
    expected = {"control": (2, 2), "keyed": (2, 1), "manual": (1, 1), "saved": (1, 1)}
    if (end["requests"], len(end["labels"])) != expected[case]:
        raise RuntimeError(f"unexpected effects for {case}")
    if case != "control" and end["status"] != "done":
        raise RuntimeError("the receipt is incomplete")
    if case == "manual" and log[1]["status"] != "uncertain":
        raise RuntimeError("retry should have stopped")
    return log
