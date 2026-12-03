"""GEPA adapter, PairedAcceptance and the DSPy metric. Fakes only; the gepa loop test needs the `gepa` extra."""

import inspect
import json
import subprocess
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from api_fakes import FakeJudge, hyp, make_items

from mitra_eval.adapters import dspy as dspy_adapter
from mitra_eval.adapters import gepa as gepa_adapter
from mitra_eval.adapters.dspy import make_dspy_metric
from mitra_eval.adapters.gepa import MitraGEPAAdapter, PairedAcceptance
from mitra_eval.api import Evaluator, JudgeUnavailable
from mitra_eval.backends import BackendError

ROOT = Path(__file__).resolve().parents[2]
SEED = {"system_prompt": "Translate."}


def translate(candidate, batch):
    """Good prompts (those containing GOOD) translate well; item i1 always fails."""
    good = "GOOD" in candidate["system_prompt"]
    return ["" if it["id"] == "i1" else hyp(int(it["id"][1:]), 95 if good else 60, "good" if good else "plain")
            for it in batch]


def ev_for(items, fake=None, **kw):
    return Evaluator("fake:j", items=items, complete=fake or FakeJudge(), **kw)


@pytest.fixture
def no_gepa(monkeypatch):
    for name in ("gepa", "gepa.core", "gepa.core.adapter"):
        monkeypatch.setitem(sys.modules, name, None)   # makes `import gepa...` raise ImportError


# ------------------------------------------------------------------------------------------- gepa adapter


def test_adapter_evaluate_without_gepa_uses_the_local_batch(items, no_gepa):
    fake = FakeJudge(errors={"item 0": [{"category": "terminology", "severity": "major", "span": "once heard",
                                          "explanation": "wrong term"}]})
    ad = MitraGEPAAdapter(translate, ev_for(items, fake))
    b = ad.evaluate(items[:3], SEED)
    assert type(b) is gepa_adapter.EvaluationBatch and b.trajectories is None and b.num_metric_calls is None
    assert b.outputs == [hyp(0, 60, "plain"), "", hyp(2, 60, "plain")]
    assert b.scores == [pytest.approx(59 / 99), 0.0, pytest.approx(59 / 99)]
    assert [set(o) for o in b.objective_scores] == [{"score", "mqm_score"}] * 3
    assert len(fake.calls) == 2                               # the failed translation cost no judge call

    b = ad.evaluate(items[:3], SEED, capture_traces=True)
    assert b.scores[0] == pytest.approx(59 / 99) and len(b.trajectories) == 3
    ds = ad.make_reflective_dataset(SEED, b, ["system_prompt"])
    recs = ds["system_prompt"]
    assert recs[0] == {"Inputs": {"source": "如是我聞 0", "preceding context": "ctx 0"},
                       "Generated Outputs": hyp(0, 60, "plain"),
                       "Feedback": "Score 60/100. 0 critical, 1 major, 0 minor.\n"
                                   '- [major, terminology] "once heard" — wrong term'}
    assert recs[1]["Feedback"] == "no translation produced" and recs[1]["Generated Outputs"] == ""
    assert "Rajagriha." not in json.dumps(ds, ensure_ascii=False)   # JSON-serialisable, no reference text
    assert ad.propose_new_texts is None


def test_adapter_lets_judge_failures_propagate(items):
    ad = MitraGEPAAdapter(translate, ev_for(items, FakeJudge(fail=lambda u: BackendError("quota"))))
    with pytest.raises(JudgeUnavailable):
        ad.evaluate(items[:2], SEED)


def _proposal(idx, after, before):
    return SimpleNamespace(subsample_indices=idx, eval_after=SimpleNamespace(outputs=after),
                           eval_before=SimpleNamespace(outputs=before))


def test_paired_acceptance_gates_on_net_pairwise_wins(items):
    fake = FakeJudge()
    acc = PairedAcceptance(ev_for(items, fake), items)
    better = _proposal([0, 2, 3], [hyp(0, 90), hyp(2, 90), hyp(3, 70)], [hyp(0, 80), hyp(2, 80), hyp(3, 70)])
    assert acc.should_accept(better, None) is True and len(fake.calls) == 4
    worse = _proposal([0, 2], [hyp(0, 70), hyp(2, 85)], [hyp(0, 80), hyp(2, 80)])
    assert acc.should_accept(worse, None) is False               # one win, one loss: net 0
    assert "1 wins, 0 ties, 1 losses" in acc.reject_reason(worse, None)
    assert [c.wins - c.losses for c in acc.history] == [2, 0]
    strict = PairedAcceptance(ev_for(items), items, min_net_wins=3)
    assert strict.should_accept(better, None) is False
    padded = _proposal([0, 0, 0], [hyp(0, 90)] * 3, [hyp(0, 80)] * 3)   # gepa pads a short minibatch with repeats
    assert strict.should_accept(padded, None) is False and strict.history[-1].n == 1
    preds = PairedAcceptance(ev_for(items), items, hyp_of=lambda p: p.translation)
    wrap = lambda hs: [SimpleNamespace(translation=h) for h in hs]  # noqa: E731
    assert preds.should_accept(_proposal([0], wrap([hyp(0, 90)]), wrap([hyp(0, 80)])), None) is True


def test_gepa_optimize_runs_the_adapter_and_the_paired_gate(items, tmp_path):
    gepa = pytest.importorskip("gepa")
    from gepa.core.adapter import EvaluationBatch
    from gepa.strategies.acceptance import AcceptanceCriterion

    train, val = make_items(12)[:6], make_items(12)[6:]
    fake = FakeJudge(cache=True)
    ev = ev_for(train + val, fake, ledger=tmp_path / "ledger.jsonl")
    seen = {"evaluate": 0, "traces": 0, "prompts": []}

    class Adapter(MitraGEPAAdapter):
        def evaluate(self, batch, candidate, capture_traces=False):
            seen["evaluate"] += 1
            seen["traces"] += capture_traces
            return super().evaluate(batch, candidate, capture_traces)

    def reflect(prompt):
        seen["prompts"].append(prompt)
        return "Here is the new instruction.\n```\nTranslate. GOOD\n```"

    acc = PairedAcceptance(ev, train)
    assert isinstance(acc, AcceptanceCriterion)
    res = gepa.optimize(seed_candidate=dict(SEED), trainset=train, valset=val, adapter=Adapter(translate, ev),
                        reflection_lm=reflect, reflection_minibatch_size=2, acceptance_criterion=acc,
                        max_metric_calls=24, stop_callbacks=[lambda state: ev.remaining() == 0],
                        run_dir=str(tmp_path / "gepa"), seed=0, logger=SimpleNamespace(log=lambda *a, **k: None))
    assert res.best_candidate == {"system_prompt": "Translate. GOOD"}
    assert res.val_aggregate_scores[res.best_idx] > res.val_aggregate_scores[0]
    assert isinstance(Adapter(translate, ev).evaluate(val[:1], SEED), EvaluationBatch)
    assert seen["evaluate"] >= 4 and seen["traces"] >= 2     # seed on val; parent, child on a minibatch; child on val
    assert acc.history and acc.history[0].wins >= 1 and acc.history[0].losses == 0
    assert "Score 60/100" in seen["prompts"][0] and "如是我聞" in seen["prompts"][0]
    assert "Rajagriha." not in seen["prompts"][0]                 # the reference never reaches the reflection LM
    kinds = [json.loads(ln)["kind"] for ln in (tmp_path / "ledger.jsonl").read_text().splitlines()]
    assert "verdict" in kinds and "comparison" in kinds
    assert ev.usage().calls == len(fake.calls) and ev.usage().cache_hits > 0


def test_gepa_run_stops_on_a_judge_failure_instead_of_scoring_zero(items):
    gepa = pytest.importorskip("gepa")
    ev = ev_for(items, FakeJudge(fail=lambda u: BackendError("quota")))
    with pytest.raises(JudgeUnavailable):
        gepa.optimize(seed_candidate=dict(SEED), trainset=items[:3], valset=items[3:],
                      adapter=MitraGEPAAdapter(translate, ev), reflection_lm=lambda p: "```\nx\n```",
                      max_metric_calls=10, logger=SimpleNamespace(log=lambda *a, **k: None))


# ------------------------------------------------------------------------------------------- dspy metric


def test_dspy_metric_accepts_every_call_shape(items):
    fake = FakeJudge(cache=True)
    metric = make_dspy_metric(ev_for(items, fake))
    inspect.signature(metric).bind(None, None, None, None, None)   # the check dspy.GEPA's constructor makes
    gold, pred = SimpleNamespace(id="i0"), SimpleNamespace(translation=hyp(0, 78))
    r2, r3, r5 = metric(gold, pred), metric(gold, pred, None), metric(gold, pred, None, "translate", [])
    assert type(r2) is dspy_adapter.ScoreWithFeedback
    assert r2.score == r3.score == r5.score == pytest.approx(77 / 99) and float(r2) == r2.score
    assert r5.feedback == "Score 78/100. 0 critical, 0 major, 0 minor." and len(fake.calls) == 1
    assert metric({"id": "i1"}, {"translation": hyp(1, 50)}).score == pytest.approx(49 / 99)   # SIMBA passes dicts
    blank = metric(gold, SimpleNamespace())
    assert (blank.score, blank.feedback) == (0.0, "no translation produced")
    custom = make_dspy_metric(ev_for(items), hyp_field="english", id_field="item_id")
    assert custom(SimpleNamespace(item_id="i2"), SimpleNamespace(english=hyp(2, 100))).score == 1.0
    with pytest.raises(KeyError):
        metric(SimpleNamespace(id="held-out"), pred)


def test_dspy_metric_returns_a_dspy_prediction_when_dspy_is_importable(items, monkeypatch):
    mod = ModuleType("dspy")
    mod.Prediction = lambda **kw: ("prediction", kw)
    monkeypatch.setitem(sys.modules, "dspy", mod)
    out = make_dspy_metric(ev_for(items))(SimpleNamespace(id="i0"), SimpleNamespace(translation=hyp(0, 100)))
    assert out == ("prediction", {"score": 1.0, "feedback": "Score 100/100. 0 critical, 0 major, 0 minor."})


# ------------------------------------------------------------------------------------------- the example


def test_example_runs_offline_end_to_end(tmp_path):
    pytest.importorskip("gepa")
    argv = [sys.executable, str(ROOT / "examples" / "gepa_translate.py"), "--fake", "--out", str(tmp_path)]
    p = subprocess.run(argv, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stderr[-2000:]
    rep = json.loads(p.stdout)
    assert rep == json.loads((tmp_path / "result.json").read_text())
    assert rep["optimized"]["system_prompt"] != rep["seed"]["system_prompt"]
    held = rep["test"]["heldout_judge"]
    assert held["judge"] != rep["judges"]["fitness"] and held["wins"] > held["losses"] and held["mean_margin"] > 0
    assert rep["val"]["optimized"] > rep["val"]["seed"]
    assert rep["budget"]["judge_calls"] > 0 and rep["budget"]["metric_calls"] > 0
    assert rep["acceptance"] and (tmp_path / "ledger.jsonl").exists()
    again = subprocess.run(argv, capture_output=True, text=True, timeout=120)
    assert again.returncode == 0 and json.loads(again.stdout)["optimized"] == rep["optimized"]   # resumes cleanly
