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
