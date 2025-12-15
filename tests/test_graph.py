import pytest

pytest.importorskip("langgraph.checkpoint.sqlite")

from tool_receipts import graph


def test_connection(tmp_path):
    with graph.saver(tmp_path / "graph.sqlite") as checkpoints:
        assert checkpoints.get_tuple({"configurable": {"thread_id": "missing"}}) is None
