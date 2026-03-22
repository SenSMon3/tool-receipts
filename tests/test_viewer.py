import json
from pathlib import Path

import pytest
from tool_receipts import viewer


def fixture():
    return json.loads((Path(__file__).resolve().parents[1] / "examples/runs.json").read_bytes())


def test_reject_incomplete_observations():
    sample = fixture()
    sample["control"].reverse()
    with pytest.raises(ValueError):
        viewer.payload(sample)


def test_safe_embedding():
    sample = fixture()
    sample["manual"][-1]["events"].append("</script>")
    assert "</script>" not in viewer.payload(sample)
    assert "%%RUNS%%" not in viewer.render(sample)
