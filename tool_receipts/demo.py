"""Run crash cases in separate processes. All effects stay in the supplied directory."""

from __future__ import annotations

import os
import subprocess
import sys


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
