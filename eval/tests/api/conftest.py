"""Fixtures for the API, harness and adapter tests. No model calls: every judge is an api_fakes.FakeJudge.

Like tests/mitra_eval, this directory has no __init__.py and every module is named test_api_*.py.
"""

from __future__ import annotations

import pytest
from api_fakes import hyp, make_items

from mitra_eval import data


@pytest.fixture
def items():
    return make_items()


@pytest.fixture
def rundir(tmp_path):
    """12 items in 6 groups, systems A (q=90) and B (q=60); B lacks i11."""
    run = tmp_path / "run"
    its = make_items(12)
    data.write_jsonl(run / "items.jsonl", its)
    data.write_jsonl(run / "systems" / "A.jsonl", [{"id": f"i{k}", "hyp": hyp(k, 90)} for k in range(12)])
    data.write_jsonl(run / "systems" / "B.jsonl", [{"id": f"i{k}", "hyp": hyp(k, 60, "beta")} for k in range(11)])
    return run
