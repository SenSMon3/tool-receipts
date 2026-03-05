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


@pytest.mark.parametrize("action,status", [("allow", "done"), ("deny", "rejected")])
def test_answer(tmp_path, capsys, action, status):
    folder = str(tmp_path)
    main(["start", folder])
    question = json.loads(capsys.readouterr().out)["review"][0]
    assert main([action, folder]) == 1
    assert main([action, folder, "--review-id", question["review_id"]]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == status


def test_event_log(tmp_path, capsys):
    main(["start", str(tmp_path), "--events"])
    assert json.loads(capsys.readouterr().out)["events"][0]["kind"] == "proposed"
