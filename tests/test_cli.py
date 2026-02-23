import json

import pytest

pytest.importorskip("langgraph.checkpoint.sqlite")

from tool_receipts.__main__ import main


def test_inspect(tmp_path, capsys):
    root = str(tmp_path)
    assert main(["status", root]) == 1
    assert main(["start", root]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["status"] == "pending" and first["review"]
    assert main(["status", root]) == 0
    assert first == json.loads(capsys.readouterr().out)
