#!/usr/bin/env python3
"""What E12's existing judge rows say about two judges on real system outputs (no new model calls).

E12 (chinese-workflow) judged ~19-26 systems per language with the BDRC rubric (reference-free, with preceding
context) under two judges. This script reads those rows and reports, per language: the score distribution of each
judge, how well the two judges agree at segment and system level, and how many system pairs each judge can
separate. It also writes the "silver" natural pairs both judges agree on by a clear margin, for `meval bench`.

    python3 scripts/e12_natural.py ../chinese-workflow [--silver-out bench/zh-v1/natural.jsonl --lang zh]
"""
import argparse, itertools, json, math, random, statistics, sys
from collections import defaultdict
from pathlib import Path

J = {"opus": "claude-cli_claude-opus-5-5", "flash": "agy_gemini-3.8-flash-high"}


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i]); r = [0.0] * len(xs); i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]: j += 1
        for k in range(i, j + 1): r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def pearson(x, y):
    mx, my = statistics.fmean(x), statistics.fmean(y)
    den = math.sqrt(sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y))
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / den if den else float("nan")


def spearman(x, y):
    return pearson(ranks(x), ranks(y))


def load(cw: Path, lang: str):
    runs = cw / "translation/experiments/E12-chunk-translation/runs"
    sc = {j: defaultdict(dict) for j in J}       # judge -> system -> item -> score
    hyp = defaultdict(dict)
    for d in sorted(runs.iterdir()):
        if "@" not in d.name or d.name.startswith("_"): continue
        f = d / f"{lang}-test.jsonl"
        if f.exists():
            for line in open(f, encoding="utf-8"):
                r = json.loads(line); hyp[d.name][r["id"]] = r.get("translation") or ""
        for j, slug in J.items():
            f = d / f"judge-{slug}-free-{lang}-test.jsonl"
            if f.exists():
                for line in open(f, encoding="utf-8"):
                    r = json.loads(line); sc[j][d.name][r["id"]] = r["score_overall"]
    return sc, hyp


def separated(a: dict, b: dict, rng, boots=400):
    ids = sorted(set(a) & set(b)); d = [a[i] - b[i] for i in ids]
    if not d: return False
    ms = sorted(statistics.fmean(rng.choice(d) for _ in d) for _ in range(boots))
    return ms[int(.025 * boots)] > 0 or ms[int(.975 * boots) - 1] < 0


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cw", type=Path); ap.add_argument("--silver-out", type=Path)
    ap.add_argument("--lang", default="zh"); ap.add_argument("--margin", type=float, default=8.0)
    a = ap.parse_args(); rng = random.Random(20261111)
    for lang in ("zh", "bo"):
        sc, hyp = load(a.cw, lang)
        systems = sorted(set(sc["opus"]) & set(sc["flash"]))
        print(f"\n## {lang}: {len(systems)} systems judged by both")
        for j in J:
            vals = [v for s in systems for v in sc[j][s].values()]
            print(f"  {j:5} n={len(vals)} mean={statistics.fmean(vals):.1f} sd={statistics.pstdev(vals):.1f} "
                  f">=95: {sum(v >= 95 for v in vals) / len(vals):.2f}  distinct values: {len(set(vals))}")
        keys = [(s, i) for s in systems for i in sc["opus"][s] if i in sc["flash"][s]]
        x, y = [sc["opus"][s][i] for s, i in keys], [sc["flash"][s][i] for s, i in keys]
        print(f"  segment level, all (system, item): Pearson {pearson(x, y):.2f}, Spearman {spearman(x, y):.2f}, n={len(keys)}")
        # within-item: remove item difficulty, which both judges share and which inflates the pooled correlation
        byi = defaultdict(list)
        for s, i in keys: byi[i].append((sc["opus"][s][i], sc["flash"][s][i]))
        wi = [spearman([p[0] for p in v], [p[1] for p in v]) for v in byi.values() if len(v) >= 5]
        wi = [w for w in wi if not math.isnan(w)]
        print(f"  segment level, within item (ranking the systems on one chunk): mean Spearman {statistics.fmean(wi):.2f} over {len(wi)} items")
        agree = dec = tie_o = tie_f = n = 0
        silver = []
        for i, _ in byi.items():
            ss = [s for s in systems if i in sc["opus"][s] and i in sc["flash"][s]]
            for s1, s2 in itertools.combinations(ss, 2):
                if hyp[s1].get(i, "").strip() == hyp[s2].get(i, "").strip(): continue
                do, df = sc["opus"][s1][i] - sc["opus"][s2][i], sc["flash"][s1][i] - sc["flash"][s2][i]
                n += 1; tie_o += do == 0; tie_f += df == 0
                if do and df:
                    dec += 1; agree += (do > 0) == (df > 0)
                if abs(do) >= a.margin and abs(df) >= a.margin and (do > 0) == (df > 0):
                    silver.append((i, s1, s2) if do > 0 else (i, s2, s1))
        print(f"  pairs of systems on one chunk: n={n}; ties opus {tie_o / n:.2f}, flash {tie_f / n:.2f}; "
              f"same winner when both decide: {agree / dec:.2f} (n={dec})")
        mo = [statistics.fmean(sc["opus"][s].values()) for s in systems]
        mf = [statistics.fmean(sc["flash"][s].values()) for s in systems]
        print(f"  system level: Spearman {spearman(mo, mf):.2f}; mean ranges opus {min(mo):.1f}-{max(mo):.1f}, flash {min(mf):.1f}-{max(mf):.1f}")
        pairs = list(itertools.combinations(systems, 2))
        for j in J:
            k = sum(separated(sc[j][s1], sc[j][s2], rng) for s1, s2 in pairs)
            print(f"  {j:5} separates {k}/{len(pairs)} system pairs at 95 % (paired bootstrap over chunks)")
        print(f"  silver natural pairs (both judges, same winner, margin >= {a.margin:g}): {len(silver)} over {len({s[0] for s in silver})} chunks")
        if a.silver_out and lang == a.lang:
            rng2 = random.Random(1); rng2.shuffle(silver)
            per = defaultdict(int); keep = []
            for i, w, l in silver:                # at most 3 pairs per chunk, so a few bad chunks do not dominate
                if per[i] < 3: per[i] += 1; keep.append((i, w, l))
            a.silver_out.parent.mkdir(parents=True, exist_ok=True)
            with open(a.silver_out, "w", encoding="utf-8") as f:
                for i, w, l in sorted(keep):
                    f.write(json.dumps({"item": i, "better_system": w, "worse_system": l, "better": hyp[w][i], "worse": hyp[l][i],
                                        "opus": [sc["opus"][w][i], sc["opus"][l][i]], "flash": [sc["flash"][w][i], sc["flash"][l][i]]},
                                       ensure_ascii=False) + "\n")
            print(f"  wrote {len(keep)} pairs to {a.silver_out}")


if __name__ == "__main__":
    sys.exit(main())
