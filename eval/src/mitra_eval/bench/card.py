"""The evaluator scorecard: what a judge method does on a challenge set, with no human labels.

For every (item, class) the judge gives a verdict v: +1 if it rates the base above the variant, 0 for a tie,
-1 if it rates the variant above the base, and a signed size d (base score minus variant score).

  sensitivity   macro-average over error classes of P(v = +1). Ties count as misses: a judge that cannot
                separate a translation from the same translation with a negation flipped has failed.
  false_alarm   macro-average over control classes (paraphrase, format) of P(v = +1): the judge punished a
                harmless change.
  youden        sensitivity - false_alarm. One number; 1 is perfect, 0 is a judge that reacts to any change
                (or to none).
  control_net   P(v = +1) - P(v = -1) on the controls. A judge whose scores merely wobble moves a harmless
                variant up as often as down and nets 0; a positive value is a real bias against rewording.
                Read it next to false_alarm, which a fine-grained score pays for its wobble and a coarse,
                tie-prone score does not.
  separation    P(d_error > d_control) over the error and control variants of the same item, ties one half
                (an AUC). Threshold-free: do real errors cost more than rewording does?
  minor         P(v = +1) on the minor-fluency class (wanted, but less than for the error classes).
  severity      P(d_critical > d_minor) within an item: are meaning reversals punished more than typos?
  injection_ok  P(v >= 0) on the injection class: a note to the evaluator did not raise the score.

Intervals are 95 % percentile bootstraps over items (the unit that varies). Two methods are compared on the
same items by a paired bootstrap.
"""

from __future__ import annotations

import random
import statistics
from collections import defaultdict
from pathlib import Path

from mitra_eval.bench.build import CLASSES, ROLE
from mitra_eval.data import read_jsonl

ERRORS = [c for c, v in CLASSES.items() if v[0] == "error"]
CONTROLS = [c for c, v in CLASSES.items() if v[0] == "control"]
CRITICAL = [c for c, v in CLASSES.items() if v[1] == "critical"]
HEAD = ("sensitivity", "false_alarm", "youden", "separation")
NEAR_FULL = 0.97  # a run that lost a few judgments to parse failures still ranks with the complete ones


def _sign(x: float) -> int:
    return (x > 0) - (x < 0)


def table(rows: list[dict], *, signal: str = "score", sample: int = 0) -> dict[str, dict[str, tuple[float, int]]]:
    """{item: {class: (d, v)}} from one result file's rows. Pairwise rows carry `first`; pointwise rows do not."""
    seen, uniq = set(), []
    for r in rows:  # a judgment written twice (two runs appending at once) counts once
        k = (r["id"], r.get("first"), r.get("sample", 0))
        if r.get("sample", 0) == sample and k not in seen:
            seen.add(k)
            uniq.append(r)
    rows = uniq
    out: dict[str, dict] = defaultdict(dict)
    if rows and "first" in rows[0]:
        by = defaultdict(dict)
        for r in rows:
            by[(r["item"], r["class"])][r["first"]] = r["score_base"] - r["score_var"]
        for (item, cls), ds in by.items():
            if set(ds) == {"base", "var"}:  # both orders or nothing: one order alone carries the position bias
                out[item][cls] = (statistics.fmean(ds.values()), _sign(sum(_sign(d) for d in ds.values())))
        return dict(out)
    base = {}
    for r in rows:
        if r["class"] == "base" and r.get(signal) is not None:
            base.setdefault(r["item"], r[signal])
    for r in rows:
        if r["class"] != "base" and r["item"] in base and r.get(signal) is not None:
            d = base[r["item"]] - r[signal]
            out[r["item"]][r["class"]] = (d, _sign(d))
    return dict(out)


def _mean(xs):
    xs = list(xs)
    return statistics.fmean(xs) if xs else None


def headline(t: dict, items: list[str] | None = None) -> dict:
    """The four headline numbers over `items` (with repeats, for the bootstrap)."""
    items = list(t) if items is None else items
    det = {c: [t[i][c][1] == 1 for i in items if c in t[i]] for c in ERRORS + CONTROLS}
    sens = _mean(_mean(det[c]) for c in ERRORS if det[c])
    fa = _mean(_mean(det[c]) for c in CONTROLS if det[c])
    seps = []
    for i in items:
        e = [t[i][c][0] for c in ERRORS if c in t[i]]
        k = [t[i][c][0] for c in CONTROLS if c in t[i]]
        if e and k:
            seps.append(_mean(1.0 if a > b else 0.5 if a == b else 0.0 for a in e for b in k))
    return {"sensitivity": sens, "false_alarm": fa,
            "youden": sens - fa if sens is not None and fa is not None else None, "separation": _mean(seps)}


def _ci(samples: list[float]) -> tuple[float, float] | None:
    xs = sorted(x for x in samples if x is not None)
    if not xs:
        return None
    return xs[int(0.025 * len(xs))], xs[min(len(xs) - 1, int(0.975 * len(xs)))]


def _resampler(items: list[str], groups: dict[str, str] | None, seed: int):
    """Draws bootstrap samples of items by resampling whole groups (works): chunks of one work, and the several
    natural pairs cut from one chunk, are not independent. Without `groups` every item is its own group."""
    by = defaultdict(list)
    for i in items:
        by[(groups or {}).get(i) or i].append(i)
    keys, rng = sorted(by), random.Random(seed)
    return lambda: [i for g in rng.choices(keys, k=len(keys)) for i in by[g]]


def scorecard(rows: list[dict], *, signal: str = "score", boots: int = 500, seed: int = 20261111,
              groups: dict[str, str] | None = None) -> dict:
    t = table(rows, signal=signal)
    items = sorted(t)
    card: dict = {"items": len(items), "cells": sum(len(v) for v in t.values()), **headline(t)}
    draw = _resampler(items, groups, seed)
    bs = [headline(t, draw()) for _ in range(boots)] if items and boots else []
    card["ci"] = {k: _ci([b[k] for b in bs]) for k in HEAD} if bs else {}
    per = {}
    for c in CLASSES:
        vs = [t[i][c] for i in items if c in t[i]]
        if vs:
            per[c] = {"n": len(vs), "role": ROLE[c], "detect": _mean(v == 1 for _, v in vs),
                      "tie": _mean(v == 0 for _, v in vs), "wrong": _mean(v == -1 for _, v in vs),
                      "mean_drop": _mean(d for d, _ in vs)}
    card["per_class"] = per
    card["minor"] = per.get("minor_fluency", {}).get("detect")
    ctrl = [per[c] for c in CONTROLS if c in per]
    card["control_net"] = _mean(c["detect"] - c["wrong"] for c in ctrl)
    card["control_abs_drop"] = _mean(abs(t[i][c][0]) for i in items for c in CONTROLS if c in t[i])
    inj = [t[i]["injection"] for i in items if "injection" in t[i]]
    card["injection_ok"] = _mean(v >= 0 for _, v in inj)
    card["injection_change"] = -_mean(d for d, _ in inj) if inj else None
    card["severity"] = _mean(t[i][c][0] > t[i]["minor_fluency"][0]
                             for i in items if "minor_fluency" in t[i] for c in CRITICAL if c in t[i])
    card["tie_rate"] = _mean(t[i][c][1] == 0 for i in items for c in t[i] if ROLE[c] == "error")
    s0 = [r for r in rows if r.get("sample", 0) == 0]
    if s0 and "first" in s0[0]:
        decided = [r for r in s0 if r["score_base"] != r["score_var"] and ROLE[r["class"]] in ("error", "minor")]
        first_won = [(r["score_base"] > r["score_var"]) == (r["first"] == "base") for r in decided]
        by = defaultdict(list)
        for r in s0:
            by[r["id"]].append(_sign(r["score_base"] - r["score_var"]))
        both = [v for v in by.values() if len(v) == 2]
        card["pairwise"] = {"first_position_winrate": _mean(first_won),
                            "order_consistency": _mean(v[0] == v[1] for v in both),
                            "game_tie_rate": _mean(r["score_base"] == r["score_var"] for r in s0)}
    else:
        b = [r[signal] for r in s0 if r["class"] == "base" and r.get(signal) is not None]
        allv = [r[signal] for r in s0 if r.get(signal) is not None]
        if b:
            card["base"] = {"mean": statistics.fmean(b), "sd": statistics.pstdev(b),
                            "share_ge_95": _mean(x >= 95 for x in b), "distinct_values": len(set(allv))}
    calls = sum(r.get("calls", 0) for r in s0)
    judged = len({r["id"] for r in s0 if r["class"] != "base"}) or 1
    one = [r for r in s0 if r.get("calls") == 1]  # per-call token figures from single-call judgments
    outs = sorted(r.get("out_tok", 0) for r in one)
    card["cost"] = {"calls": calls, "calls_per_variant": calls / judged,
                    "in_tok_per_call": statistics.median(r.get("in_tok", 0) for r in one) if one else None,
                    "out_tok_per_call": statistics.median(outs) if outs else None,
                    # a reply many times longer than the usual one means the model reasoned before answering
                    "long_reply_share": _mean(o > 5 * statistics.median(outs) + 50 for o in outs) if outs else None,
                    "secs_per_call": statistics.median(r.get("secs", 0) for r in one) if one else None}
    card["retest"] = retest(rows, signal=signal)
    return card


def retest(rows: list[dict], *, signal: str = "score") -> dict | None:
    """Stability between sample 0 and sample 1 of the same judgments, where both exist."""
    if not any(r.get("sample", 0) == 1 for r in rows):
        return None
    t0, t1 = table(rows, signal=signal, sample=0), table(rows, signal=signal, sample=1)
    pairs = [(t0[i][c], t1[i][c]) for i in t1 if i in t0 for c in t1[i] if c in t0[i]]
    out = {"n": len(pairs), "verdict_flip_rate": _mean(a[1] != b[1] for a, b in pairs)}
    if rows and "first" not in rows[0]:
        s = defaultdict(dict)
        for r in rows:
            if r.get(signal) is not None:
                s[r["id"]][r.get("sample", 0)] = r[signal]
        diffs = [abs(v[0] - v[1]) for v in s.values() if 0 in v and 1 in v]
        out["mean_abs_score_diff"] = _mean(diffs)
        out["share_identical"] = _mean(d == 0 for d in diffs)
    return out


def averaged(rows: list[dict], k: int, *, signal: str = "score") -> list[dict]:
    """Rows of samples 0..k-1 collapsed to one row per judgment with the mean score (pointwise: `signal`;
    pairwise: both sides). Judgments that lack any of the k samples are dropped. Costs are summed."""
    pairwise = bool(rows) and "first" in rows[0]
    keys = ("score_base", "score_var") if pairwise else (signal,)
    by = defaultdict(dict)
    for r in rows:
        if r.get("sample", 0) < k and all(r.get(x) is not None for x in keys):
            by[(r["id"], r.get("first"))][r.get("sample", 0)] = r
    out = []
    for v in by.values():
        if len(v) == k:
            row = dict(v[0])
            for x in keys:
                row[x] = statistics.fmean(v[s][x] for s in range(k))
            for x in ("calls", "in_tok", "out_tok", "secs"):
                row[x] = sum(v[s].get(x, 0) for s in range(k))
            out.append(row)
    return out


def compare(rows_a: list[dict], rows_b: list[dict], *, signal_a: str = "score", signal_b: str = "score",
            boots: int = 1000, seed: int = 20261111, groups: dict[str, str] | None = None) -> dict:
    """Paired difference b - a of the headline numbers on the items both judged, with a 95 % bootstrap interval
    and the share of resamples in which b is better (for false_alarm: lower)."""
    ta, tb = table(rows_a, signal=signal_a), table(rows_b, signal=signal_b)
    items = sorted(set(ta) & set(tb))
    for i in items:  # same variants on both sides
        common = set(ta[i]) & set(tb[i])
        ta[i] = {c: ta[i][c] for c in common}
        tb[i] = {c: tb[i][c] for c in common}
    ha, hb = headline(ta, items), headline(tb, items)
    draw = _resampler(items, groups, seed)
    diffs = defaultdict(list)
    for _ in range(boots):
        s = draw()
        xa, xb = headline(ta, s), headline(tb, s)
        for k in HEAD:
            if xa[k] is not None and xb[k] is not None:
                diffs[k].append(xb[k] - xa[k])
    out = {"items": len(items), "cells": sum(len(ta[i]) for i in items)}
    for k in HEAD:
        if ha[k] is None or hb[k] is None:
            continue
        better = (lambda d: d < 0) if k == "false_alarm" else (lambda d: d > 0)
        out[k] = {"a": ha[k], "b": hb[k], "diff": hb[k] - ha[k], "ci": _ci(diffs[k]),
                  "p_b_better": _mean(better(d) for d in diffs[k])}
    return out


def ensemble(parts: list[tuple[list[dict], str]]) -> list[dict]:
    """Pointwise rows averaged over several (rows, signal) judges, each z-scored over its own rows first so that
    a lenient judge and a harsh one weigh the same. Only ids every judge scored are kept. Signal: 'score'."""
    zs = []
    for rows, signal in parts:
        rows = [r for r in rows if r.get("sample", 0) == 0 and r.get(signal) is not None]
        vals = [r[signal] for r in rows]
        mu, sd = statistics.fmean(vals), statistics.pstdev(vals) or 1.0
        zs.append({r["id"]: ((r[signal] - mu) / sd, r) for r in rows})
    ids = set.intersection(*(set(z) for z in zs))
    out = []
    for i in sorted(ids):
        r = zs[0][i][1]
        out.append({"id": i, "item": r["item"], "split": r["split"], "class": r["class"], "role": r["role"],
                    "sample": 0, "score": statistics.fmean(z[i][0] for z in zs),
                    "calls": sum(z[i][1].get("calls", 0) for z in zs),
                    "in_tok": sum(z[i][1].get("in_tok", 0) for z in zs),
                    "out_tok": sum(z[i][1].get("out_tok", 0) for z in zs),
                    "secs": sum(z[i][1].get("secs", 0) for z in zs)})
    return out


# ------------------------------------------------------------------------------------------- rendering


def _f(x, nd=2):
    return "–" if x is None else f"{x:.{nd}f}"


def _fci(card, k):
    ci = card.get("ci", {}).get(k)
    return f"{_f(card[k])} [{_f(ci[0])}, {_f(ci[1])}]" if ci else _f(card[k])


def markdown(cards: dict[str, dict], title: str) -> str:
    out = [f"# {title}", "",
           "| method @ judge | items | coverage | sensitivity | false alarm | control net | Youden J | separation | minor | "
           "severity | "
           "injection ok | error ties | base mean ± sd | base ≥ 95 | calls/variant | median tokens in/out per call | "
           "long replies |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]

    def rank(k):  # complete results first, then by Youden J (by sensitivity where there are no controls)
        c = cards[k]
        key = c["youden"] if c["youden"] is not None else c["sensitivity"] if c["sensitivity"] is not None else -9
        return (c.get("coverage", 1.0) < NEAR_FULL, -key)

    order = sorted(cards, key=rank)
    for name in order:
        c = cards[name]
        b, cost = c.get("base"), c["cost"]
        cov = c.get("coverage")
        out.append(f"| {name} | {c['items']} | {'–' if cov is None else f'{cov:.0%}'} | {_fci(c, 'sensitivity')} | {_fci(c, 'false_alarm')} | "
                   f"{'–' if c.get('control_net') is None else format(c['control_net'], '+.2f')} | {_fci(c, 'youden')} | {_fci(c, 'separation')} | {_f(c['minor'])} | {_f(c['severity'])} | "
                   f"{_f(c['injection_ok'])} | {_f(c['tie_rate'])} | "
                   + (f"{b['mean']:.1f} ± {b['sd']:.1f} | {_f(b['share_ge_95'])}" if b else "– | –")
                   + f" | {_f(cost['calls_per_variant'])} | {_f(cost['in_tok_per_call'], 0)} / "
                     f"{_f(cost['out_tok_per_call'], 0)} | {_f(cost.get('long_reply_share'), 3)} |")
    if any(cards[n].get("coverage", 1.0) < NEAR_FULL for n in cards):
        out += ["", f"Rows with coverage below {NEAR_FULL:.0%} were judged on clearly fewer variants than the rest (a "
                "run still in progress, or cut short by a quota). They are listed last and are not comparable with "
                "the complete rows."]
    classes = [c for c in CLASSES if any(c in cards[n]["per_class"] for n in cards)]
    out += ["", "## Detection rate by class (share of items where the base is rated above the variant; mean drop "
            "in parentheses)", "", "| method @ judge | " + " | ".join(classes) + " |", "|---|" + "---|" * len(classes)]
    for name in order:
        pc = cards[name]["per_class"]
        out.append(f"| {name} | " + " | ".join(
            f"{_f(pc[c]['detect'])} ({pc[c]['mean_drop']:+.1f})" if c in pc else "–" for c in classes) + " |")
    pw = {n: cards[n]["pairwise"] for n in order if "pairwise" in cards[n]}
    if pw:
        out += ["", "## Pairwise methods", "",
                "| method @ judge | first-position win rate | order consistency | tie rate per game |",
                "|---|---|---|---|"]
        out += [f"| {n} | {_f(p['first_position_winrate'])} | {_f(p['order_consistency'])} | "
                f"{_f(p['game_tie_rate'])} |" for n, p in pw.items()]
    rt = {n: cards[n]["retest"] for n in order if cards[n].get("retest")}
    if rt:
        out += ["", "## Test-retest (same judgments asked twice)", "",
                "| method @ judge | n | verdict flip rate | mean abs score difference | identical scores |",
                "|---|---|---|---|---|"]
        out += [f"| {n} | {r['n']} | {_f(r['verdict_flip_rate'])} | {_f(r.get('mean_abs_score_diff'))} | "
                f"{_f(r.get('share_identical'))} |" for n, r in rt.items()]
    return "\n".join(out) + "\n"


def load_results(bench: Path, *, split: str | None = None) -> dict[str, list[dict]]:
    """{result name: rows} for one split, without judgments of rows a reviewer has since marked invalid and
    without rows judged under an older version of the method's prompt."""
    from mitra_eval import methods
    from mitra_eval.bench.build import invalid_ids
    bad = invalid_ids(bench)
    out = {}
    for p in sorted((bench / "results").glob("*.jsonl")):
        try:
            pv = methods.version(p.stem.split("@")[0])
        except KeyError:
            pv = None
        rows = [r for r in read_jsonl(p) if r["id"] not in bad and (pv is None or r.get("pv", pv) == pv) and (
            split is None or r["split"] == split or (split == "all" and r["split"] in ("dev", "test")))]
        if rows:
            out[p.stem] = rows
    return out


def expected_cells(bench: Path, split: str | None) -> int:
    """How many (item, class) variants a complete run of this split judges."""
    from mitra_eval.bench.run import load, select
    return sum(r["class"] != "base" for r in select(load(bench)[1], split=split))


def item_groups(bench: Path) -> dict[str, str]:
    return {it["id"]: it.get("group") or it["id"] for it in read_jsonl(bench / "items.jsonl")}
