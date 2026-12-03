"""Choose discriminative items for the arena (Sebastian's leaderboard: "we kept only sentences where models
actually diverge, dropped anything whose reference text repeats elsewhere, and balanced across language pairs").

Divergence of an item = mean over system pairs of (100 - chrF(a, b)), symmetrised. No model calls.
"""

from __future__ import annotations

import itertools
import re
from collections import Counter, defaultdict


def _ngrams(s: str, n: int) -> Counter:
    s = re.sub(r"\s+", "", s)
    return Counter(s[i:i + n] for i in range(len(s) - n + 1))


def chrf(hyp: str, ref: str, *, order: int = 6, beta: float = 2.0) -> float:
    """Character n-gram F-score (Popović 2015; sacreBLEU defaults: order 6, beta 2, whitespace ignored), 0-100."""
    precs, recs = [], []
    for n in range(1, order + 1):
        h, r = _ngrams(hyp, n), _ngrams(ref, n)
        if not h or not r:
            continue
        m = sum((h & r).values())
        precs.append(m / sum(h.values()))
        recs.append(m / sum(r.values()))
    if not precs:
        return 100.0 if re.sub(r"\s+", "", hyp) == re.sub(r"\s+", "", ref) else 0.0
    p, r = sum(precs) / len(precs), sum(recs) / len(recs)
    if p + r == 0:
        return 0.0
    b2 = beta * beta
    return 100 * (1 + b2) * p * r / (b2 * p + r)


def divergence(hyps: list[str]) -> float:
    pairs = list(itertools.combinations(hyps, 2))
    if not pairs:
        return 0.0
    return sum(100 - (chrf(a, b) + chrf(b, a)) / 2 for a, b in pairs) / len(pairs)


def _key(s: str) -> str:
    return re.sub(r"\W+", "", s.lower())


def select(items: dict[str, dict], systems: dict[str, dict[str, str]], n: int) -> list[dict]:
    """Return up to n items (with their divergence), balanced across languages, most divergent first."""
    ref_count = Counter(_key(it["ref"]) for it in items.values())
    by_lang = defaultdict(list)
    for iid, it in items.items():
        hyps = [s[iid] for s in systems.values() if s.get(iid)]
        if len(hyps) < len(systems) or ref_count[_key(it["ref"])] > 1:
            continue
        by_lang[it["lang"]].append({"id": iid, "lang": it["lang"], "divergence": round(divergence(hyps), 3)})
    for v in by_lang.values():
        v.sort(key=lambda x: (-x["divergence"], x["id"]))
    langs = sorted(by_lang)
    picked, i = [], 0
    while len(picked) < n and any(i < len(by_lang[lg]) for lg in langs):  # round-robin across languages
        for lg in langs:
            if i < len(by_lang[lg]) and len(picked) < n:
                picked.append(by_lang[lg][i])
        i += 1
    return picked
