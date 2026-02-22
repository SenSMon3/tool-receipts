import os

import pytest

pytest.importorskip("langgraph.checkpoint.sqlite")

from tool_receipts import demo


def test_read_counts(tmp_path):
    desk = demo.LabelDesk(tmp_path / "receiver.sqlite", keyed=False)
    desk.send(demo.request(), key=None)
    row = demo.snapshot(tmp_path, "control", "interrupt", 86)
    assert row["labels"] == [1] and row["requests"] == 1


def test_refuse_reuse(tmp_path):
    with pytest.raises(FileExistsError):
        demo.matrix(tmp_path)


@pytest.mark.skipif(os.environ.get("RUN_CRASH_LAB") != "1", reason="starts nine workers")
def test_hard_exit(tmp_path):
    runs = demo.matrix(tmp_path / "lab")
    assert runs["control"][-1]["labels"] == [1, 2]
    assert runs["manual"][1]["status"] == "uncertain"
    assert runs["keyed"][-1]["events"][-2:] == ["reclaimed", "completed"]
    assert runs["saved"][0]["status"] == "done"
