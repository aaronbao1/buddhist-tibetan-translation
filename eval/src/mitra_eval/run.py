"""Runners: absolute scoring, the pairwise arena, the Elo leaderboard, and judge agreement.

Outputs are append-only JSONL keyed by what was judged, so an interrupted run resumes where it stopped and a
re-run only judges what is new (new systems, new items). Model calls are additionally cached by prompt.
"""

from __future__ import annotations

import hashlib
import itertools
import math
import random
import statistics
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from mitra_eval import elo, judge, prompts
from mitra_eval.data import append_jsonl, read_jsonl


def _progress(done: int, total: int, fails: int) -> None:
    if done == total or done % 10 == 0:
        print(f"  {done}/{total} done, {fails} failed", file=sys.stderr, flush=True)


def _pool(tasks, fn, out: Path, jobs: int) -> tuple[int, int]:
    done = fails = 0
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        futs = {ex.submit(fn, t): t for t in tasks}
        for f in as_completed(futs):
            try:
                append_jsonl(out, f.result())
            except Exception as e:  # noqa: BLE001  (one bad item must not kill a long run)
                fails += 1
                print(f"  failed {futs[f]}: {e}", file=sys.stderr)
            done += 1
            _progress(done, len(futs), fails)
    return done - fails, fails


# --------------------------------------------------------------------------------------------- absolute


def score(items: dict, systems: dict, spec: str, out: Path, *, ids: list[str] | None = None, mqm: bool = False,
          jobs: int = 4, complete=None) -> tuple[int, int]:
    have = {(r["item"], r["system"], r.get("mqm", False)) for r in read_jsonl(out)} if out.exists() else set()
    tasks = [(iid, s) for s in sorted(systems) for iid in (ids or sorted(items))
             if systems[s].get(iid) and (iid, s, mqm) not in have]
    print(f"score: {len(tasks)} calls to {spec} ({len(have)} already done)", file=sys.stderr)
    kw = {"complete": complete} if complete else {}

    def one(t):
        iid, s = t
        v = judge.absolute(items[iid], systems[s][iid], spec, mqm=mqm, **kw)
        return {"item": iid, "lang": items[iid]["lang"], "system": s, "mqm": mqm, **v, "judge": spec,
                "prompt": prompts.version()}

    return _pool(tasks, one, out, jobs)


def score_table(rows: list[dict], *, boots: int = 1000, seed: int = 20261110) -> list[dict]:
    by_sys = defaultdict(dict)
    for r in rows:
        by_sys[r["system"]][r["item"]] = r["score"]
    out = []
    rng = random.Random(seed)
    for s, d in by_sys.items():
        vals = list(d.values())
        bs = sorted(statistics.fmean(rng.choice(vals) for _ in vals) for _ in range(boots))
        out.append({"system": s, "mean": round(statistics.fmean(vals), 2), "n": len(vals),
                    "ci_lo": round(bs[int(0.025 * boots)], 2), "ci_hi": round(bs[int(0.975 * boots) - 1], 2)})
    out.sort(key=lambda r: -r["mean"])
    return out


# --------------------------------------------------------------------------------------------- arena


def _first(iid: str, a: str, b: str, seed: int) -> str:
    h = hashlib.sha256(f"{seed}|{iid}|{a}|{b}".encode()).digest()
    return a if h[0] % 2 == 0 else b


def plan(ids: list[str], systems: dict, *, orders: str = "both", seed: int = 20261110) -> list[tuple]:
    """(item, a, b, first) with a < b. orders='both': both presentations; 'random': one, chosen per comparison."""
    tasks = []
    for iid in ids:
        present = sorted(s for s in systems if systems[s].get(iid))
        for a, b in itertools.combinations(present, 2):
            firsts = (a, b) if orders == "both" else (_first(iid, a, b, seed),)
            tasks.extend((iid, a, b, f) for f in firsts)
    return tasks


def arena(items: dict, systems: dict, ids: list[str], spec: str, out: Path, *, orders: str = "both",
          jobs: int = 4, complete=None) -> tuple[int, int]:
    have = {(r["item"], r["a"], r["b"], r["first"]) for r in read_jsonl(out)} if out.exists() else set()
    tasks = [t for t in plan(ids, systems, orders=orders) if t not in have]
    print(f"arena: {len(tasks)} calls to {spec} ({len(have)} already done)", file=sys.stderr)
    kw = {"complete": complete} if complete else {}

    def one(t):
        iid, a, b, first = t
        second = b if first == a else a
        v = judge.pairwise(items[iid], systems[first][iid], systems[second][iid], spec, **kw)
        sc = {first: v["score_1"], second: v["score_2"]}
        res = 1.0 if sc[a] > sc[b] else 0.0 if sc[a] < sc[b] else 0.5
        return {"item": iid, "lang": items[iid]["lang"], "a": a, "b": b, "first": first, "score_a": sc[a],
                "score_b": sc[b], "result": res, "cached": v["cached"], "judge": spec, "prompt": prompts.version()}

    return _pool(tasks, one, out, jobs)


def games(rows: list[dict], *, systems: set[str] | None = None, lang: str | None = None) -> list[tuple]:
    return [(r["item"], r["a"], r["b"], r["result"]) for r in rows
            if (lang is None or r["lang"] == lang) and (systems is None or (r["a"] in systems and r["b"] in systems))]


def leaderboard(rows: list[dict], *, boots: int = 200, systems: set[str] | None = None) -> dict:
    names = sorted(systems or {s for r in rows for s in (r["a"], r["b"])})
    rows = [r for r in rows if r["a"] in names and r["b"] in names]  # summary stats cover the same games as the board
    gs = games(rows, systems=set(names))
    board = elo.table(gs, names, boots=boots)
    pw = defaultdict(list)
    for r in rows:
        if r["a"] in names and r["b"] in names:
            pw[r["a"]].append(r["score_a"])
            pw[r["b"]].append(r["score_b"])
    for row in board:
        row["pairwise_mean"] = round(statistics.fmean(pw[row["system"]]), 2) if pw[row["system"]] else None
    langs = sorted({r["lang"] for r in rows})
    per_lang = {}
    if len(langs) > 1:
        for lg in langs:
            per_lang[lg] = {r["system"]: r for r in elo.table(games(rows, systems=set(names), lang=lg), names,
                                                                boots=boots)}
    decided = [r for r in rows if r["result"] != 0.5]
    first_wins = sum((r["result"] == 1.0) == (r["first"] == r["a"]) for r in decided)
    return {"board": board, "per_lang": per_lang, "comparisons": len(rows),
            "items": len({r["item"] for r in rows}), "tie_rate": round(1 - len(decided) / len(rows), 4) if rows else None,
            "first_position_winrate": round(first_wins / len(decided), 4) if decided else None,
            "order_consistency": order_consistency(rows)}


def order_consistency(rows: list[dict]) -> float | None:
    """Share of (item, a, b) judged in both orders whose two verdicts agree (ties count as agreeing only with ties)."""
    by = defaultdict(list)
    for r in rows:
        by[(r["item"], r["a"], r["b"])].append(r["result"])
    both = [v for v in by.values() if len(v) == 2]
    return round(sum(v[0] == v[1] for v in both) / len(both), 4) if both else None


# --------------------------------------------------------------------------------------------- agreement


def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def spearman(x: list[float], y: list[float]) -> float | None:
    if len(x) < 3:
        return None
    rx, ry = _ranks(x), _ranks(y)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return round(num / den, 4) if den else None


def agreement(rows1: list[dict], rows2: list[dict], *, boots: int = 0) -> dict:
    k = lambda r: (r["item"], r["a"], r["b"], r["first"])  # noqa: E731
    m2 = {k(r): r for r in rows2}
    pairs = [(r, m2[k(r)]) for r in rows1 if k(r) in m2]
    systems = sorted({s for r, _ in pairs for s in (r["a"], r["b"])})
    common1 = [r for r, _ in pairs]
    common2 = [r for _, r in pairs]
    e1 = {r["system"]: r["elo"] for r in elo.table(games(common1), systems, boots=boots)}
    e2 = {r["system"]: r["elo"] for r in elo.table(games(common2), systems, boots=boots)}
    decided = [(a, b) for a, b in pairs if a["result"] != 0.5 and b["result"] != 0.5]
    return {"shared_comparisons": len(pairs), "systems": len(systems),
            "verdict_agreement": round(sum(a["result"] == b["result"] for a, b in pairs) / len(pairs), 4)
            if pairs else None,
            "decided_agreement": round(sum(a["result"] == b["result"] for a, b in decided) / len(decided), 4)
            if decided else None,
            "elo_spearman": spearman([e1[s] for s in systems], [e2[s] for s in systems]),
            "elo": {s: [round(e1[s], 1), round(e2[s], 1)] for s in sorted(systems, key=lambda s: -e1[s])}}
