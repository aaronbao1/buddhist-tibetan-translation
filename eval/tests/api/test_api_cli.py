"""`meval split | source-view | score-one | compare`: the JSON CLI that non-Python harnesses and agents use."""

import io
import json

import pytest
from api_fakes import FakeJudge, hyp

from mitra_eval import cli, data, harness, harness_cli
from mitra_eval.backends import BackendError

J = "fake:j"


@pytest.fixture
def judge(monkeypatch):
    fake = FakeJudge(cache=True)
    monkeypatch.setattr(harness_cli, "COMPLETE", fake)
    return fake


def _out(capsys):
    return capsys.readouterr().out.strip()


def test_split_and_source_view(rundir, tmp_path, capsys):
    assert cli.main(["split", str(rundir), "--seed", "3"]) == 0
    assert json.loads(_out(capsys)) == {"train": 4, "val": 4, "test": 4}
    assert json.loads((rundir / "splits.json").read_text()) == harness.make_splits(rundir, seed=3, force=True)
    with pytest.raises(SystemExit, match="exists"):
        cli.main(["split", str(rundir)])
    assert cli.main(["split", str(rundir), "--fractions", "opt=.5", "held=.5", "--force"]) == 0
    assert json.loads(_out(capsys)) == {"opt": 6, "held": 6}
    with pytest.raises(SystemExit):
        cli.main(["split", str(rundir), "--fractions", "nonsense", "--force"])

    out = tmp_path / "src.jsonl"
    assert cli.main(["source-view", str(rundir), str(out), "--split", "opt"]) == 0
    assert "6 items" in _out(capsys)
    rows = data.read_jsonl(out)
    assert len(rows) == 6 and all(set(r) == {"id", "lang", "src", "ctx"} for r in rows)
    assert cli.main(["source-view", str(rundir), str(out)]) == 0 and len(data.read_jsonl(out)) == 12


def test_score_one_prints_the_verdict_as_json(rundir, tmp_path, judge, capsys, monkeypatch):
    hf = tmp_path / "hyp.txt"
    hf.write_text(hyp(3, 78), encoding="utf-8")
    led = tmp_path / "ledger.jsonl"
    argv = ["score-one", str(rundir), "--item", "i3", "--judge", J, "--ledger", str(led)]
    assert cli.main([*argv, "--hyp-file", str(hf), "--json"]) == 0
    v = json.loads(_out(capsys))
    assert v["item_id"] == "i3" and v["raw"] == 78 and v["score"] == pytest.approx(77 / 99) and v["method"] == "mqm"
    assert v["feedback"].startswith("Score 78/100") and v["judge"] == J and v["flags"] == [] and v["cached"] is False
    assert cli.main([*argv, "--hyp", hyp(3, 78), "--method", "da", "--json"]) == 0
    assert json.loads(_out(capsys))["objectives"] == {"score": pytest.approx(77 / 99)}
    monkeypatch.setattr("sys.stdin", io.StringIO(hyp(3, 78)))
    assert cli.main([*argv, "--hyp-file", "-", "--json"]) == 0
    assert json.loads(_out(capsys))["cached"] is True
    assert cli.main([*argv, "--hyp", hyp(3, 78)]) == 0               # without --json: the feedback text
    assert _out(capsys).startswith("0.7778  Score 78/100.")
    assert [r["kind"] for r in data.read_jsonl(led)] == ["verdict"] * 4
    with pytest.raises(SystemExit):
        cli.main(["score-one", str(rundir), "--item", "i3", "--json"])     # one of --hyp / --hyp-file is required


def test_score_one_respects_the_split_and_reports_judge_failure(rundir, judge, capsys):
    harness.make_splits(rundir)
    held = harness.split_ids(rundir, "test")[0]
    with pytest.raises(SystemExit, match="not in split train"):
        cli.main(["score-one", str(rundir), "--item", held, "--hyp", "x q=1", "--split", "train", "--judge", J])
    assert judge.calls == []
    assert cli.main(["score-one", str(rundir), "--item", held, "--hyp", "", "--split", "test", "--json"]) == 0
    assert json.loads(_out(capsys))["flags"] == ["empty"]
    judge.fail = lambda user: BackendError("quota")
    with pytest.raises(SystemExit, match="judge unavailable"):
        cli.main(["score-one", str(rundir), "--item", "i0", "--hyp", hyp(0, 50), "--judge", J, "--json"])


def test_compare_two_registered_systems(rundir, judge, capsys):
    assert cli.main(["compare", str(rundir), "--candidate", "A", "--baseline", "B", "--judge", J, "--json"]) == 0
    c = json.loads(_out(capsys))
    assert (c["n"], c["wins"], c["ties"], c["losses"]) == (11, 11, 0, 0)   # B lacks i11
    assert c["win_rate"] == 1.0 and c["mean_margin"] == pytest.approx(0.3) and c["p_sign"] < 0.01
    assert c["candidate"] == "A" and c["baseline"] == "B" and c["skipped"] == 1 and len(c["per_item"]) == 11
    assert len(judge.calls) == 22

    assert cli.main(["compare", str(rundir), "--candidate", "B", "--baseline", "A", "--judge", J, "--limit", "3"]) == 0
    out = _out(capsys)
    assert out.startswith("B vs A: 0 wins, 0 ties, 3 losses over 3 items") and "sign test" in out
    assert len(judge.calls) == 22                                       # the reversed pairs are the cached prompts

    harness.make_splits(rundir)
    n = len(set(harness.split_ids(rundir, "val")) - {"i11"})
    assert cli.main(["compare", str(rundir), "--candidate", "A", "--baseline", "B", "--judge", J, "--split", "val",
                     "--pair-method", "pair-noref", "--json"]) == 0
    c = json.loads(_out(capsys))
    assert c["n"] == n and c["method"] == "pair-noref"
    with pytest.raises(SystemExit, match="unknown system"):
        cli.main(["compare", str(rundir), "--candidate", "A", "--baseline", "Z", "--judge", J])
