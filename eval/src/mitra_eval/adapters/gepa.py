"""GEPA adapter and a pairwise acceptance gate, matching gepa 0.1.4 (`GEPAAdapter` is a Protocol: no subclassing).

    adapter = MitraGEPAAdapter(translate, ev)        # translate: (candidate, items) -> list[str], "" on failure
    gepa.optimize(seed_candidate={"system_prompt": SEED}, trainset=train, valset=val, adapter=adapter,
                  reflection_lm=reflect, acceptance_criterion=PairedAcceptance(ev, train), ...)

Why it looks the way it does:
  - One scoring call serves traces and plain evaluation alike. GEPA compares minibatch scores (traces on) with
    validation scores (traces off); two prompts would give one translation two scores.
  - A blank translation is a harness failure and scores 0.0 with a reason. A judge failure raises out of
    `evaluate`: with gepa's default `raise_on_exception=True` the run stops and resumes from `run_dir`, instead of
    learning that a good prompt is bad. Do not set `raise_on_exception=False` without a stop callback on
    `ev.remaining()`: a failed `evaluate` adds no metric calls, so `max_metric_calls` alone would never end the run.
  - `translate` must be cached on (candidate, item) (see harness.CachedTranslator): the reflective step re-runs the
    parent on every minibatch and does not read gepa's own evaluation cache.
  - PairedAcceptance replaces `sum(after) > sum(before)`: with absolute scores at the ceiling a three-item sum is a
    coin flip, and the pairwise judge in both orders is the stronger signal for accept/reject.

gepa is imported only when a batch is built, so this module imports without it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping, Sequence

from mitra_eval.api import Comparison, Evaluator

Translate = Callable[[dict, list], list]


@dataclass
class EvaluationBatch:
    """Stand-in for gepa.core.adapter.EvaluationBatch (same fields) when gepa is not installed."""
    outputs: list
    scores: list[float]
    trajectories: list | None = None
    objective_scores: list[dict[str, float]] | None = None
    num_metric_calls: int | None = None


def _batch(**kw):
    try:
        from gepa.core.adapter import EvaluationBatch as cls
    except ImportError:
        cls = EvaluationBatch
    return cls(**kw)


class MitraGEPAAdapter:
    """DataInst = item dict, RolloutOutput = str (the translation), Trajectory = {item, hyp, verdict}."""

    propose_new_texts = None  # use gepa's default reflective proposer

    def __init__(self, translate: Translate, evaluator: Evaluator):
        self.translate, self.ev = translate, evaluator

    def evaluate(self, batch: list[dict], candidate: dict[str, str], capture_traces: bool = False):
        hyps = [h or "" for h in self.translate(candidate, batch)]
        vs = self.ev.score_batch([(it["id"], h) for it, h in zip(batch, hyps)])  # blank -> 0.0, no judge call
        trajs = [{"item": it, "hyp": h, "verdict": v} for it, h, v in zip(batch, hyps, vs)] if capture_traces else None
        return _batch(outputs=hyps, scores=[v.score for v in vs], trajectories=trajs,
                      objective_scores=[dict(v.objectives) for v in vs])

    def make_reflective_dataset(self, candidate: dict[str, str], eval_batch,
                                components_to_update: list[str]) -> Mapping[str, Sequence[Mapping[str, Any]]]:
        recs = [{"Inputs": {"source": t["item"]["src"], "preceding context": t["item"].get("ctx", "")},
                 "Generated Outputs": t["hyp"], "Feedback": t["verdict"].feedback}
                for t in eval_batch.trajectories or []]
        return {name: recs for name in components_to_update}


class PairedAcceptance:
    """gepa AcceptanceCriterion: accept a child when it nets at least `min_net_wins` pairwise wins over its parent
    on the minibatch both were run on. `hyp_of` maps a rollout output to its text (under DSPy outputs are
    Predictions: `hyp_of=lambda p: p.translation`). Every comparison is kept in `.history`."""

    def __init__(self, evaluator: Evaluator, trainset: Sequence, min_net_wins: int = 1,
                 hyp_of: Callable[[Any], str] = lambda out: out):
        self.ev, self.train, self.k, self.hyp_of = evaluator, trainset, min_net_wins, hyp_of
        self.history: list[Comparison] = []
        self._by: dict[int, Comparison] = {}

    def should_accept(self, proposal, state) -> bool:
        ids = [self.train[i]["id"] for i in proposal.subsample_indices]   # a list trainset has integer DataIds
        after = [self.hyp_of(o) or "" for o in proposal.eval_after.outputs]
        before = [self.hyp_of(o) or "" for o in proposal.eval_before.outputs]
        rows = dict.fromkeys(zip(ids, after, before))      # gepa pads a short minibatch with repeated items
        c = self._by[id(proposal)] = self.ev.compare(*(list(col) for col in zip(*rows)))
        self.history.append(c)
        return c.wins - c.losses >= self.k

    def reject_reason(self, proposal, state) -> str:
        """Optional gepa hook: the log line for a rejected proposal."""
        c = self._by.get(id(proposal))
        return (f"paired judge: {c.wins} wins, {c.ties} ties, {c.losses} losses against the parent "
                f"(needs a net of {self.k})") if c else "rejected by the paired judge"
