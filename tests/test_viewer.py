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
