"""Judge methods behind one interface, so the benchmark, the API and the optimizer adapters can swap them.

A pointwise method is ``fn(item, hyp, spec, *, sample=0, complete=...) -> dict`` and returns at least
``score`` (0-100, higher is better). It may add other numeric signals named in ``Method.signals``, an ``errors``
list of ``{category, severity, span, explanation}``, and ``cached``.

A pairwise method is ``fn(item, hyp1, hyp2, spec, *, sample=0, complete=...) -> dict`` and returns ``score_1``
and ``score_2`` for the translations as presented (0-100; a forced-choice method returns 100/0, or 50/50 for a
tie). Position handling (both orders) belongs to the caller.

Register a new method with ``@register(...)``; see ``variants.py`` for the improvement candidates.
"""

from __future__ import annotations

import hashlib
import inspect
import re
import sys
from dataclasses import dataclass
from typing import Callable

from bdrc_eval import judge as bdrc_judge
from mitra_eval import judge

POINT, PAIR = "pointwise", "pairwise"
WEIGHTS = judge.WEIGHTS


@dataclass(frozen=True)
class Method:
    name: str
    kind: str
    fn: Callable
    doc: str
    signals: tuple[str, ...] = ("score",)
    needs_ref: bool = True


REGISTRY: dict[str, Method] = {}


def register(name: str, kind: str, doc: str, *, signals: tuple[str, ...] = ("score",), needs_ref: bool = True):
    def deco(fn):
        if name in REGISTRY:
            raise ValueError(f"method {name!r} registered twice")
        REGISTRY[name] = Method(name, kind, fn, doc, signals, needs_ref)
        return fn
    return deco


def get(name: str) -> Method:
    import mitra_eval.variants  # noqa: F401  (registers the improvement candidates)
    import mitra_eval.unsaturate  # noqa: F401  (registers anti-saturation judges J1-J4)
    if name not in REGISTRY:
        raise KeyError(f"unknown method {name!r}; have {sorted(REGISTRY)}")
    return REGISTRY[name]


def version(name: str) -> str:
    """Short hash of what defines a method's judgments: its function's source and every upper-case string
    constant of its module that the source names (the prompt templates). Stored with each benchmark row, so rows
    judged under an older prompt are never mixed with new ones."""
    m = get(name)
    fn = m.fn
    src = ""
    while hasattr(fn, "__wrapped__"):  # a guarded method: the wrapper's source and constants, then the inner one's
        src += inspect.getsource(sys.modules[fn.__module__])
        fn = fn.__wrapped__
    src += inspect.getsource(fn)
    mod = sys.modules[fn.__module__]
    consts = sorted({c for c in re.findall(r"\b[A-Z][A-Z0-9_]{2,}\b", src) if isinstance(getattr(mod, c, None), str)})
    blob = "\x00".join([src, *(f"{c}={getattr(mod, c)}" for c in consts)])
    if fn.__module__ == __name__:  # the pre-benchmark methods delegate to judge.py / bdrc_eval: hash their prompts
        from bdrc_eval import prompts as bdrc_prompts
        from mitra_eval import prompts
        blob += prompts.version() + bdrc_prompts.SHA256["PROMPT_TEMPLATE"]
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:12]


def names() -> list[str]:
    import mitra_eval.variants  # noqa: F401
    import mitra_eval.unsaturate  # noqa: F401
    return sorted(REGISTRY)


def mqm_score(errors: list[dict]) -> float:
    """100 minus the GEMBA-MQM penalty (25 / 5 / 1), floored at 0."""
    return float(max(0, 100 - sum(WEIGHTS.get(str(e.get("severity", "")).lower(), 0) for e in errors)))


# ------------------------------------------------------------------ the methods that existed before the benchmark


@register("da", POINT, "Sebastian absolute: GEMBA-DA with reference, one 1-100 score")
def da(item, hyp, spec, *, sample=0, complete=judge._complete):
    return judge.absolute(item, hyp, spec, sample=sample, complete=complete)


@register("mqm", POINT, "Sebastian MQM: GEMBA-MQM errors first, then a 1-100 score, with reference",
          signals=("score", "mqm_score"))
def mqm(item, hyp, spec, *, sample=0, complete=judge._complete):
    v = judge.absolute(item, hyp, spec, mqm=True, sample=sample, complete=complete)
    return {**v, "mqm_score": mqm_score(v["errors"])}


@register("pair", PAIR, "Sebastian arena: two translations with reference, a 1-100 score each")
def pair(item, hyp1, hyp2, spec, *, sample=0, complete=judge._complete):
    return judge.pairwise(item, hyp1, hyp2, spec, sample=sample, complete=complete)


@register("bdrc", POINT, "Forgues BDRC v1 rubric, blind: no reference, no context, overall + 4 dimensions + MQM",
          signals=("score", "mqm_score"), needs_ref=False)
def bdrc(item, hyp, spec, *, sample=0, complete=judge._complete):
    def shifted(s, system, user, *, sample=0, **kw):  # his retries vary `sample`; keep ours on top of it
        return complete(s, system, user, sample=sample + base, **kw)
    base = sample * 100000
    v = bdrc_judge.judge_one(item, "candidate", judge.norm(hyp), spec, blind=True, complete=shifted)
    errors = [{"category": e["category"], "severity": e["severity"], "span": e["span"],
               "explanation": e["description"]} for e in v["mqm_errors"]]
    return {"score": v["score_overall"], "mqm_score": mqm_score(errors), "errors": errors,
            "flags": {k: v[k] for k in bdrc_judge.FLAGS}, "dims": {k: v[k] for k in bdrc_judge.SCORES[1:]},
            "rationale": v["rationale"], "cached": v["cached"]}
