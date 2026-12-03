"""One judge call -> one validated verdict. The completion function is injectable so tests need no model."""

from __future__ import annotations

import json
import re
from typing import Callable

from mitra_eval import prompts
from mitra_eval.backends import complete as _complete

WEIGHTS = {"minor": 1, "major": 5, "critical": 25}  # GEMBA-MQM
Complete = Callable[..., object]


class JudgeError(ValueError):
    pass


def extract_json(text: str) -> dict:
    """The first JSON object in a reply, tolerating code fences and surrounding prose."""
    t = re.sub(r"```(?:json)?", "", text or "")
    dec = json.JSONDecoder()
    start = t.find("{")
    while start != -1:
        try:
            d, _ = dec.raw_decode(t, start)
            if isinstance(d, dict):
                return d
        except json.JSONDecodeError:
            pass
        start = t.find("{", start + 1)
    raise JudgeError(f"no JSON object in reply: {(text or '')[:200]!r}")


def _score(d: dict, key: str) -> float:
    v = d.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise JudgeError(f"missing or non-numeric {key!r}")
    if not 0 <= v <= 100:  # 0 tolerated (some models use 0 for "nothing"), clamped to the 1-100 scale
        raise JudgeError(f"{key}={v} outside 1-100")
    return float(max(1, v))


def _mqm(d: dict, hyp: str, src: str) -> dict:
    errs = d.get("errors")
    if not isinstance(errs, list):
        raise JudgeError("missing 'errors' list")
    out = []
    for e in errs:
        if not isinstance(e, dict):
            raise JudgeError("non-object error")
        sev = str(e.get("severity", "")).lower()
        if sev not in WEIGHTS:
            raise JudgeError(f"unknown severity {sev!r}")
        span = str(e.get("span", ""))
        cat = str(e.get("category", "")).lower()
        out.append({"category": cat, "severity": sev, "span": span, "explanation": str(e.get("explanation", "")),
                    "span_found": bool(span) and (span in hyp or ("omission" in cat and span in src))})
    return {"errors": out, "mqm_penalty": sum(WEIGHTS[e["severity"]] for e in out)}


def _call(fn: Complete, spec: str, system: str, user: str, sample: int, parse, retries: int):
    last: Exception | None = None
    for attempt in range(retries):
        c = fn(spec, system, user, sample=sample + 1000 * attempt)
        try:
            return parse(extract_json(c.text)), c
        except JudgeError as e:
            last = e
    raise JudgeError(f"{spec}: no valid verdict after {retries} tries: {last}")


def norm(hyp: str) -> str:
    return "\n".join(line.strip() for line in (hyp or "").strip().splitlines()).strip()


def absolute(item: dict, hyp: str, spec: str, *, mqm: bool = False, sample: int = 0, retries: int = 3,
             complete: Complete = _complete) -> dict:
    hyp = norm(hyp)
    user = prompts.absolute(item, hyp, mqm=mqm)

    def parse(d):
        v = {"score": _score(d, "score")}
        if mqm:
            v.update(_mqm(d, hyp, item["src"]))
        return v

    v, c = _call(complete, spec, prompts.system(item), user, sample, parse, retries)
    return {**v, "cached": getattr(c, "cached", False)}


def pairwise(item: dict, hyp1: str, hyp2: str, spec: str, *, sample: int = 0, retries: int = 3,
             complete: Complete = _complete) -> dict:
    """Scores for the translations as presented: score_1 belongs to hyp1 (shown first)."""
    user = prompts.pairwise(item, norm(hyp1), norm(hyp2))

    def parse(d):
        return {"score_1": _score(d, "score_1"), "score_2": _score(d, "score_2")}

    v, c = _call(complete, spec, prompts.system(item), user, sample, parse, retries)
    return {**v, "cached": getattr(c, "cached", False)}
