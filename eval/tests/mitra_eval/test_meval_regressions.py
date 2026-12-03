"""Regression tests for four known bugs in src/mitra_eval. Not collected by default (the file name does not
match test_*.py) because the code is deliberately unchanged. After `git apply docs/mitra_eval-bugfixes.patch`:

    uv run pytest tests/mitra_eval/known_bugs.py
"""


# ---- from tests/mitra_eval/test_meval_cli.py
import json
import pytest
from mitra_eval import cli, data

JUDGE = "fake:j"


def _arena_rows(row, langs=("zh",)):
    rows = []
    for lg in langs:
        for k in range(4):
            iid = f"{lg}{k}"
            for first in ("A", "B"):
                rows.append(row(iid, "A", "B", first, 90, 40, lg))
            for first in ("A", "C"):
                rows.append(row(iid, "A", "C", first, 90, 20, lg))
            for first in ("B", "C"):
                rows.append(row(iid, "B", "C", first, 60 if k else 30, 30, lg))  # one tie pair
    return rows


def _out(capsys):
    return capsys.readouterr().out.strip()


def test_elo_boots_zero_with_two_languages(rundir, row, capsys):
    jd = data.judge_dir(rundir, JUDGE)
    data.write_jsonl(jd / "arena.jsonl", _arena_rows(row, langs=("bo", "zh")))
    assert cli.main(["elo", str(rundir), "--judge", JUDGE, "--boots", "0"]) == 0
    assert "## bo" in _out(capsys)


# ---- from tests/mitra_eval/test_meval_run.py
import pytest
from mitra_eval import prompts, run
from mitra_eval.data import read_jsonl


def test_leaderboard_systems_filter_restricts_summary_stats(row):
    rows = [row("i1", "A", "B", "A", 90, 10), row("i1", "A", "C", "A", 90, 10), row("i2", "B", "C", "C", 50, 50)]
    lb = run.leaderboard(rows, boots=0, systems={"A", "B"})
    assert lb["comparisons"] == 1
    assert lb["items"] == 1
    assert lb["tie_rate"] == 0.0


def test_leaderboard_empty_rows():
    lb = run.leaderboard([], boots=0)
    assert lb["board"] == [] and lb["tie_rate"] is None


def test_agreement_no_overlap(row):
    ag = run.agreement([row("i1", "A", "B", "A", 9, 1)], [row("i2", "A", "B", "A", 9, 1)])
    assert ag["shared_comparisons"] == 0 and ag["verdict_agreement"] is None
