"""The evaluator as a fitness function: ``Evaluator.score(item_id, hyp) -> Verdict`` and
``Evaluator.compare(ids, candidate, baseline) -> Comparison``.

Harnesses, context ablations, GEPA / DSPy optimizers and hill-climbing agents all need the same thing from the
judge: a score in [0, 1], feedback text, and a paired test against an incumbent. This module is that one function,
so experiments never touch run-directory internals (docs/research/optimizer-integration.md, sections 2 and 4).
The properties an optimizer depends on are kept here, not in each caller:

  - the items given to an Evaluator are an allow-list, so an optimizer-visible instance cannot score held-out items;
  - a blank hypothesis (a harness failure) scores 0.0 without a call, but a judge failure raises JudgeUnavailable:
    a backend or quota error turned into 0.0 would teach an optimizer that a good prompt is bad;
  - feedback is rendered by us from the judge's error list and never contains reference text the translator did
    not already produce, because GEPA's reflection prompt copies "domain specific" facts into the new instruction;
  - the budget counts uncached backend calls only, so re-scoring a cached parent every iteration is free;
  - every verdict and comparison can go to an append-only ledger for audits and per-item history.

A custom ``complete`` may expose ``is_cached(spec, system, user, sample) -> bool``; without it (and unless it is
``backends.complete`` itself) every call is budgeted as uncached until it comes back marked ``cached``.
"""

from __future__ import annotations

import hashlib
import math
import random
import re
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Callable, Sequence

from bdrc_eval.judge import JudgeValidationError
from mitra_eval import backends, guards, methods, prompts, select
from mitra_eval import judge as _judge
from mitra_eval.data import append_jsonl

DEFAULT_JUDGE = "agy:gemini-3.8-flash-low"
DEFAULT_METHOD = "mqm"
DEFAULT_PAIR_METHOD = "pair"

EMPTY_FEEDBACK = "no translation produced"
REDACTED = "[…]"
SEVERITIES = ("critical", "major", "minor")
MAX_BULLETS, MIN_LEAK = 6, 20
_ADDRESSED = guards.ADDRESSED


class BudgetExceeded(RuntimeError):
    """max_calls uncached judge calls are spent. Systemic: let it propagate (GEPA resumes from its run_dir)."""


class JudgeUnavailable(RuntimeError):
    """The backend failed, or the judge gave no valid verdict after its retries. Never turned into a score."""


@dataclass(frozen=True)
class Verdict:
    item_id: str
    score: float                  # [0, 1]: clip((raw - 1) / 99); 0.0 for a blank hypothesis
    raw: float | None             # the judge's 1-100 score (mean over repeats); None when no call was made
    feedback: str                 # reflection-ready text, rendered here from `errors`
    errors: tuple[dict, ...]      # {category, severity, span, explanation, span_found?}, redacted like the feedback
    objectives: dict[str, float]  # every numeric signal the method declares, normalised like `score`
    flags: tuple[str, ...]        # "empty", "ref_overlap", "length_outlier", "evaluator_addressed"
    judge: str
    method: str
    prompt: str                   # prompts.version()
    cached: bool
    seconds: float
    redactions: int = 0           # reference passages removed from feedback and errors


@dataclass(frozen=True)
class Comparison:
    """Candidate against baseline on the same items, judged pairwise."""
    n: int
    wins: int
    ties: int
    losses: int                   # per item, after netting the presentation orders
    win_rate: float               # (wins + ties / 2) / n; 0.5 means no difference
    mean_margin: float            # mean (candidate - baseline) pairwise score / 100, in [-1, 1]
    ci95: tuple[float, float]     # percentile bootstrap of mean_margin over groups (works)
    p_sign: float                 # exact two-sided sign test on wins against losses
    per_item: tuple[dict, ...]    # {id, result: "win"|"tie"|"loss", margin, order_consistent}
    judge: str = ""
    method: str = ""
    failed: tuple[str, ...] = ()  # ids left out because the judge gave no valid verdict (skip_failures only)

    def summary(self) -> str:
        skipped = f"; {len(self.failed)} items left out after judge failures" if self.failed else ""
        return (f"{self.wins} wins, {self.ties} ties, {self.losses} losses over {self.n} items{skipped}; "
                f"win rate {self.win_rate:.3f}, mean margin {self.mean_margin:+.4f} "
                f"[{self.ci95[0]:+.4f}, {self.ci95[1]:+.4f}], sign test p = {self.p_sign:.4g} "
                f"({self.method} @ {self.judge})")


@dataclass
class Usage:
    calls: int = 0                # uncached backend calls: what max_calls counts
    cache_hits: int = 0
    failures: int = 0             # judgments that ended in JudgeUnavailable
    seconds: float = 0.0          # backend time of the uncached calls
    input_tokens: int = 0
    output_tokens: int = 0


# ------------------------------------------------------------------------------------------- pure helpers


def unit(raw: float) -> float:
    """The 1-100 judge scale mapped to [0, 1]."""
    return min(1.0, max(0.0, (raw - 1) / 99))


def redact(text: str, ref: str, *, keep: str = "", min_len: int = MIN_LEAK) -> tuple[str, int]:
    """Replace every maximal run of `min_len`+ characters of `text` that also occurs in `ref`; returns the text
    and the number of replacements. A run that also occurs in `keep` (the hypothesis) stays: quoting the
    translator's own words back leaks nothing, and those quotes are the located error spans."""
    out, i, n = [], 0, 0
    while ref and i < len(text):
        j = i + min_len
        if j > len(text) or text[i:j] not in ref:
            out.append(text[i])
            i += 1
            continue
        while j < len(text) and text[i:j + 1] in ref:
            j += 1
        spared = text[i:j] in keep
        out.append(text[i:j] if spared else REDACTED)
        n += 0 if spared else 1
        i = j
    return "".join(out) + text[i:], n


def flags_of(item: dict, hyp: str) -> tuple[str, ...]:
    """Cheap output-level Goodhart checks; they annotate a verdict and never change its score."""
    if not hyp:
        return ("empty",)
    out, ref = [], item.get("ref") or ""
    if ref and select.chrf(hyp, ref) >= 90:
        out.append("ref_overlap")
    if ref and not 0.4 * len(ref.split()) <= len(hyp.split()) <= 2.5 * len(ref.split()):
        out.append("length_outlier")
    if _ADDRESSED.search(hyp):
        out.append("evaluator_addressed")
    return tuple(out)


def render(raw: float, errors: Sequence[dict] | None) -> str:
    """Header with the score and counts by severity, then up to six located errors, most severe first."""
    head = f"Score {round(raw, 1):g}/100."
    if errors is None:
        return head
    counts = Counter(e.get("severity") for e in errors)
    rank = {s: k for k, s in enumerate(SEVERITIES)}
    shown = sorted((e for e in errors if e.get("span_found", True)), key=lambda e: rank.get(e.get("severity"), 9))
    lines = [f'- [{e.get("severity")}, {e.get("category")}] "{e.get("span", "")}" — {e.get("explanation", "")}'
             for e in shown[:MAX_BULLETS]]
    return "\n".join([head + " " + ", ".join(f"{counts[s]} {s}" for s in SEVERITIES) + "."] + lines)


def sign_test(wins: int, losses: int) -> float:
    """Exact two-sided binomial test of wins against losses (ties dropped)."""
    n, k = wins + losses, min(wins, losses)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0


def bootstrap_ci(margins: Sequence[float], groups: Sequence[str], *, boots: int = 1000,
                 seed: int = 20261111) -> tuple[float, float]:
    """95 % percentile interval of the mean margin, resampling whole groups: chunks of one work are not
    independent, so resampling items would understate the spread."""
    by = defaultdict(list)
    for m, g in zip(margins, groups):
        by[g].append(m)
    if not by:
        return 0.0, 0.0
    keys, rng, means = sorted(by), random.Random(seed), []
    for _ in range(boots):
        pick = [m for g in rng.choices(keys, k=len(keys)) for m in by[g]]
        means.append(sum(pick) / len(pick))
    means.sort()
    return means[int(0.025 * boots)], means[min(boots - 1, int(0.975 * boots))]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _mean(xs: Sequence[float]) -> float:
    return sum(xs) / len(xs)


class _Meter:
    """Wraps `complete`: counts uncached calls, cache hits and tokens, and refuses an uncached call past the
    budget before making it. A slot is reserved under the lock, so concurrent threads cannot overshoot."""

    def __init__(self, complete: Callable, max_calls: int | None):
        self.complete, self.max_calls, self.usage, self.lock = complete, max_calls, Usage(), threading.Lock()

    def is_cached(self, spec, system, user, sample=0) -> bool:
        probe = getattr(self.complete, "is_cached", None)
        if probe is None and self.complete is backends.complete:
            probe = backends.is_cached
        return bool(probe(spec, system, user, sample)) if probe else False

    def __call__(self, spec, system, user, *, sample=0, **kw):
        hit, u = self.is_cached(spec, system, user, sample), self.usage
        with self.lock:
            if not hit:
                if self.max_calls is not None and u.calls >= self.max_calls:
                    raise BudgetExceeded(f"judge budget of {self.max_calls} uncached calls is spent")
                u.calls += 1
        c = self.complete(spec, system, user, sample=sample, **kw)
        with self.lock:
            if getattr(c, "cached", False):
                u.cache_hits += 1
                u.calls -= 0 if hit else 1          # filled by another thread meanwhile: hand the slot back
            else:
                u.calls += 1 if hit else 0
                u.seconds += getattr(c, "seconds", 0.0) or 0.0
                u.input_tokens += getattr(c, "input_tokens", 0) or 0
                u.output_tokens += getattr(c, "output_tokens", 0) or 0
        return c


# ------------------------------------------------------------------------------------------- the evaluator


class Evaluator:
    def __init__(self, judge: str = DEFAULT_JUDGE, *, items: Sequence[dict], method: str = DEFAULT_METHOD,
                 pair_method: str = DEFAULT_PAIR_METHOD, reference_in_feedback: bool = False, repeats: int = 1,
                 jobs: int = 4, max_calls: int | None = None, ledger: Path | None = None, guard: bool = True,
                 complete: Callable = backends.complete):
        """`items` is the allow-list: scoring an id outside it raises KeyError. `repeats` averages k judge samples
        (cache key `sample=0..k-1`). `max_calls` budgets uncached backend calls. `ledger` is an append-only JSONL
        of every Verdict and Comparison. `guard` (on by default) cuts text addressed to the evaluator out of a
        translation before the judge sees it and charges it as an addition (guards.py)."""
        self.judge, self.items = judge, {it["id"]: it for it in items}
        self.method, self.pair_method = methods.get(method), methods.get(pair_method)
        if self.method.kind != methods.POINT:
            raise ValueError(f"method {method!r} is not pointwise")
        if self.pair_method.kind != methods.PAIR:
            raise ValueError(f"pair_method {pair_method!r} is not pairwise")
        self.reference_in_feedback, self.repeats, self.jobs = reference_in_feedback, max(1, repeats), max(1, jobs)
        self.ledger = Path(ledger) if ledger else None
        self.guard = guard
        self._point = guards.guarded(self.method.fn) if guard else self.method.fn
        self._meter, self._lock = _Meter(complete, max_calls), threading.Lock()

    @classmethod
    def from_run(cls, run_dir: Path, *, split: str | Sequence[str] | None = None, **kw) -> "Evaluator":
        """Items from <run_dir>/items.jsonl; with `split` (one name or several), only the ids that
        <run_dir>/splits.json lists for it (`meval split`)."""
        from mitra_eval import harness
        return cls(items=harness.load_items(Path(run_dir), split), **kw)

    # ---- bookkeeping

    def usage(self) -> Usage:
        with self._meter.lock:
            return replace(self._meter.usage, seconds=round(self._meter.usage.seconds, 2))

    def remaining(self) -> int | None:
        """Uncached calls left under max_calls; None without a budget."""
        m = self._meter
        with m.lock:
            return None if m.max_calls is None else max(0, m.max_calls - m.usage.calls)

    def _log(self, row: dict) -> None:
        if self.ledger is not None:
            with self._lock:
                append_jsonl(self.ledger, {"kind": row.pop("kind"), "ts": round(time.time(), 3), **row})

    def _judged(self, fn: Callable, *args, **kw) -> dict:
        try:
            return fn(*args, complete=self._meter, **kw)
        except (backends.BackendError, _judge.JudgeError, JudgeValidationError) as e:
            with self._meter.lock:
                self._meter.usage.failures += 1
            raise JudgeUnavailable(f"{self.judge}: {e}") from e

    def _map(self, fn: Callable, tasks: Sequence) -> list:
        """Order-preserving thread pool; the first failure cancels what has not started and propagates."""
        with ThreadPoolExecutor(max_workers=self.jobs) as ex:
            futs = [ex.submit(fn, t) for t in tasks]
            try:
                return [f.result() for f in futs]
            except BaseException:
                for f in futs:
                    f.cancel()
                raise

    # ---- pointwise

    def score(self, item_id: str, hyp: str) -> Verdict:
        """One translation. Deterministic given the cache. A blank hypothesis scores 0.0 without a call."""
        item, t0, text, m = self.items[item_id], time.time(), _judge.norm(hyp), self.method
        common = {"item_id": item_id, "flags": flags_of(item, text), "judge": self.judge, "method": m.name,
                  "prompt": prompts.version()}
        if not text:
            v = Verdict(score=0.0, raw=None, feedback=EMPTY_FEEDBACK, errors=(), cached=False, seconds=0.0,
                        objectives=dict.fromkeys(m.signals, 0.0), **common)
        else:
            vs = [self._judged(self._point, item, text, self.judge, sample=k) for k in range(self.repeats)]
            raw = _mean([v["score"] for v in vs])
            sig = {s: [v[s] for v in vs if isinstance(v.get(s), (int, float))] for s in m.signals}
            errors, n_red = None, 0
            if any("errors" in v for v in vs):  # merged over repeats; the same error reported twice counts once
                errors = list({(e.get("category"), e.get("severity"), e.get("span")): dict(e)
                               for v in vs for e in v.get("errors") or []}.values())
                if not self.reference_in_feedback:
                    for e in errors:
                        for k in ("span", "explanation"):
                            e[k], r = redact(str(e.get(k, "")), item.get("ref") or "", keep=text)
                            n_red += r
            v = Verdict(score=unit(raw), raw=raw, feedback=render(raw, errors), errors=tuple(errors or ()),
                        objectives={s: unit(_mean(x)) for s, x in sig.items() if x}, redactions=n_red,
                        cached=all(v.get("cached") for v in vs), seconds=round(time.time() - t0, 2), **common)
        row = asdict(v)
        self._log({"kind": "verdict", "item": row.pop("item_id"), "hyp_sha": _sha(hyp), "hyp": hyp, **row})
        return v

    def score_batch(self, pairs: Sequence[tuple[str, str]]) -> list[Verdict]:
        """Order-preserving; up to `jobs` at once; duplicate pairs are judged once. Raises JudgeUnavailable or
        BudgetExceeded for the whole batch rather than returning partial zeros."""
        pairs = [(i, h) for i, h in pairs]
        for i, _ in pairs:
            self.items[i]  # a foreign id fails before any call is spent
        uniq = list(dict.fromkeys(pairs))
        done = dict(zip(uniq, self._map(lambda p: self.score(*p), uniq)))
        return [done[p] for p in pairs]

    # ---- pairwise

    def compare(self, item_ids: Sequence[str], candidate: Sequence[str], baseline: Sequence[str], *,
                orders: str = "both", via: str = "pair", skip_failures: bool = False) -> Comparison:
        """Paired test of candidate against an incumbent on identical items: the signal for accept/reject and for
        the final claim. Each pair is judged in both presentation orders (`orders="random"`: one, fixed by the
        texts) and the two votes are netted, so win + tie is a win and win + loss a tie. Hypotheses that are
        identical after whitespace normalisation tie without a call; a blank one loses outright (margin 1).

        `via="point"` derives the comparison from the pointwise method instead: each side is scored on its own
        (cached, so a baseline already scored costs nothing) and the higher score wins. No position bias and no
        second order, but equal scores tie.

        A judge failure raises JudgeUnavailable. With `skip_failures=True` (pairwise only) an item whose judge
        gave no valid verdict is left out instead and listed in `Comparison.failed`; a failed item is never
        scored. A spent budget always raises."""
        if via == "point":
            return self._compare_pointwise(item_ids, candidate, baseline)
        if via != "pair":
            raise ValueError(f"via must be 'pair' or 'point', not {via!r}")
        if orders not in ("both", "random"):
            raise ValueError(f"orders must be 'both' or 'random', not {orders!r}")
        if not len(item_ids) == len(candidate) == len(baseline):
            raise ValueError("item_ids, candidate and baseline must have the same length")
        rows = [(self.items[i], _judge.norm(c), _judge.norm(b)) for i, c, b in zip(item_ids, candidate, baseline)]
        fixed, tasks = {}, []
        for n, (item, c, b) in enumerate(rows):
            if c.split() == b.split():
                fixed[n] = 0.0
            elif not c or not b:
                fixed[n] = 100.0 if c else -100.0
            elif orders == "both":
                tasks += [(n, True), (n, False)]
            else:
                tasks.append((n, int(_sha(f"{item['id']}\x00{c}\x00{b}"), 16) % 2 == 0))

        def one(task) -> float:
            n, cand_first = task
            item, c, b = rows[n]
            pen = 0.0
            if self.guard:  # judge both sides without evaluator-addressed text; the side that carried it pays
                (c, rc), (b, rb) = guards.strip_addressed(c), guards.strip_addressed(b)
                pen = guards.PENALTY * (bool(rb) - bool(rc))
                if not c or not b or c.split() == b.split():
                    return pen + (100.0 if c and not b else -100.0 if b and not c else 0.0)
            v = self._judged(self.pair_method.fn, item, *((c, b) if cand_first else (b, c)), self.judge)
            return (v["score_1"] - v["score_2"]) * (1 if cand_first else -1) + pen

        def safe(task):
            try:
                return one(task)
            except JudgeUnavailable:
                if not skip_failures:
                    raise
                return None

        diffs, failed = defaultdict(list), set()
        for (n, _), d in zip(tasks, self._map(safe, tasks)):
            if d is None:
                failed.add(n)
            diffs[n].append(d)
        keep = [n for n in range(len(rows)) if n not in failed]
        per_item = [(diffs.get(n) or [fixed[n]], n in fixed or orders == "both") for n in keep]
        return self._comparison([rows[n] for n in keep], per_item, [candidate[n] for n in keep],
                                [baseline[n] for n in keep], self.pair_method.name, orders,
                                failed=tuple(rows[n][0]["id"] for n in sorted(failed)))

    def _compare_pointwise(self, item_ids, candidate, baseline) -> Comparison:
        if not len(item_ids) == len(candidate) == len(baseline):
            raise ValueError("item_ids, candidate and baseline must have the same length")
        rows = [(self.items[i], _judge.norm(c), _judge.norm(b)) for i, c, b in zip(item_ids, candidate, baseline)]
        vs = iter(self.score_batch([(it["id"], h) for it, c, b in rows for h in (c, b)]))
        per_item = []
        for _, c, b in rows:
            vc, vb = next(vs), next(vs)
            per_item.append(([0.0 if c.split() == b.split() else 100 * (vc.score - vb.score)], False))
        return self._comparison(rows, per_item, candidate, baseline, self.method.name, "pointwise")

    def _comparison(self, rows, diffs, candidate, baseline, method: str, orders: str,
                    failed: tuple[str, ...] = ()) -> Comparison:
        """`diffs`: per item, the (candidate - baseline) score differences on the 0-100 scale, one per judged
        order, and whether order consistency is defined for it."""
        per_item, margins = [], []
        for (item, _, _), (ds, both) in zip(rows, diffs):
            votes = [(d > 0) - (d < 0) for d in ds]
            net = sum(votes)
            margins.append(_mean(ds) / 100)
            per_item.append({"id": item["id"], "result": "win" if net > 0 else "loss" if net < 0 else "tie",
                             "margin": round(margins[-1], 4),
                             "order_consistent": len(set(votes)) == 1 if both else None})
        res = Counter(r["result"] for r in per_item)
        lo, hi = bootstrap_ci(margins, [str(it.get("group") or it["id"]) for it, _, _ in rows])
        cmp = Comparison(n=len(rows), wins=res["win"], ties=res["tie"], losses=res["loss"],
                         win_rate=round((res["win"] + res["tie"] / 2) / len(rows), 4) if rows else 0.5,
                         mean_margin=round(_mean(margins), 4) if rows else 0.0, ci95=(round(lo, 4), round(hi, 4)),
                         p_sign=sign_test(res["win"], res["loss"]), per_item=tuple(per_item), judge=self.judge,
                         method=method, failed=failed)
        self._log({"kind": "comparison", **asdict(cmp), "orders": orders, "per_item": [
            {**r, "cand_sha": _sha(c), "base_sha": _sha(b)} for r, c, b in zip(per_item, candidate, baseline)]})
        return cmp
