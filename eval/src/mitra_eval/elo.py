"""Bradley-Terry maximum likelihood on the Elo scale, with item-bootstrap confidence intervals.

A game is (item, a, b, result) with result 1 (a wins), 0 (b wins) or 0.5 (tie). Ties count half a win to each
side. The fit is Hunter's (2004) MM algorithm with a weak prior: every system plays one virtual win and one
virtual loss against an anchor of fixed strength, which keeps undefeated or winless systems finite and shrinks
small-sample ratings toward the field. Ratings are shifted so the field mean is 1500. 400 Elo points = 10x odds,
so a 100-point gap is about a 64 % win probability.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict


def fit(games: list[tuple], systems: list[str] | None = None, *, prior: float = 1.0, iters: int = 2000,
        tol: float = 1e-10) -> dict[str, float]:
    names = sorted(systems or {s for g in games for s in (g[1], g[2])})
    idx = {s: i for i, s in enumerate(names)}
    k = len(names)
    if k == 0:
        return {}
    wins = [prior] * k                 # virtual: `prior` wins against the anchor ...
    pair_n = defaultdict(float)
    for _, a, b, res in games:
        i, j = idx[a], idx[b]
        wins[i] += res
        wins[j] += 1 - res
        pair_n[(min(i, j), max(i, j))] += 1
    anchor_n = 2 * prior               # ... out of 2*prior virtual games (one win, one loss)
    nbrs = defaultdict(list)
    for (i, j), n in pair_n.items():
        nbrs[i].append((j, n))
        nbrs[j].append((i, n))
    p = [1.0] * k
    for _ in range(iters):
        new = []
        for i in range(k):
            denom = anchor_n / (p[i] + 1.0) + sum(n / (p[i] + p[j]) for j, n in nbrs[i])
            new.append(wins[i] / denom if denom > 0 else p[i])
        delta = max(abs(math.log(a / b)) for a, b in zip(new, p))
        p = new
        if delta < tol:
            break
    elo = [400 * math.log10(x) for x in p]
    shift = 1500 - sum(elo) / k
    return {s: elo[idx[s]] + shift for s in names}


def bootstrap(games: list[tuple], systems: list[str], *, n: int = 200, seed: int = 20261110,
              prior: float = 1.0) -> dict[str, tuple[float, float]]:
    """95 % percentile CI per system, resampling items (the unit that varies) and refitting."""
    by_item = defaultdict(list)
    for g in games:
        by_item[g[0]].append(g)
    items = sorted(by_item)
    rng = random.Random(seed)
    samples = defaultdict(list)
    for _ in range(n):
        gs = [g for it in (rng.choice(items) for _ in items) for g in by_item[it]]
        for s, v in fit(gs, systems, prior=prior).items():
            samples[s].append(v)
    out = {}
    for s, vs in samples.items():
        vs.sort()
        out[s] = (vs[int(0.025 * len(vs))], vs[min(len(vs) - 1, int(math.ceil(0.975 * len(vs))) - 1)])
    return out


def win_prob(elo_a: float, elo_b: float) -> float:
    return 1 / (1 + 10 ** ((elo_b - elo_a) / 400))


def table(games: list[tuple], systems: list[str], *, boots: int = 200, prior: float = 1.0) -> list[dict]:
    ratings = fit(games, systems, prior=prior)
    ci = bootstrap(games, systems, n=boots, prior=prior) if boots else {}
    played, won = defaultdict(int), defaultdict(float)
    for _, a, b, res in games:
        played[a] += 1
        played[b] += 1
        won[a] += res
        won[b] += 1 - res
    rows = []
    for s in sorted(systems, key=lambda x: -ratings[x]):
        rows.append({"system": s, "elo": round(ratings[s], 1),
                     "ci_lo": round(ci[s][0], 1) if s in ci else None,
                     "ci_hi": round(ci[s][1], 1) if s in ci else None,
                     "winrate": round(won[s] / played[s], 4) if played[s] else None, "games": played[s]})
    for r, row in enumerate(rows, 1):
        row["rank"] = r
    return rows
