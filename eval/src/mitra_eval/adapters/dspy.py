"""DSPy metric over the evaluator, matching dspy 3.5.0's call shapes with one function:

    dspy.Evaluate, SIMBA      metric(example, prediction)
    MIPROv2 bootstrapping     metric(example, prediction, trace)
    dspy.GEPA                 metric(gold, pred, trace, pred_name, pred_trace)

It returns `dspy.Prediction(score=, feedback=)`, which dspy.GEPA reads as score-with-feedback and which the other
optimizers treat as a number. dspy.GEPA calls the metric twice per reflection example; the judge cache makes the
second call free and identical. dspy is imported on first use, so this module imports without it (and then
returns a small stand-in with the same two fields).
"""

from __future__ import annotations

from collections.abc import Mapping

from mitra_eval.api import Evaluator


class ScoreWithFeedback:
    """Stand-in for dspy.Prediction(score=, feedback=) when dspy is not installed."""

    def __init__(self, score: float, feedback: str):
        self.score, self.feedback = score, feedback

    def __float__(self) -> float:
        return float(self.score)

    def __repr__(self) -> str:
        return f"ScoreWithFeedback(score={self.score!r}, feedback={self.feedback!r})"


def _result(score: float, feedback: str):
    try:
        import dspy
    except ImportError:
        return ScoreWithFeedback(score, feedback)
    return dspy.Prediction(score=score, feedback=feedback)


def _get(obj, name: str):
    return obj.get(name) if isinstance(obj, Mapping) else getattr(obj, name, None)


def make_dspy_metric(evaluator: Evaluator, *, hyp_field: str = "translation", id_field: str = "id"):
    """The example must carry the item id in `id_field`; the prediction carries the translation in `hyp_field`
    (a missing or blank one is a harness failure and scores 0.0)."""

    def metric(gold, pred, trace=None, pred_name=None, pred_trace=None):
        v = evaluator.score(_get(gold, id_field), _get(pred, hyp_field) or "")
        return _result(v.score, v.feedback)

    return metric
