"""`meval bench ...`: build a challenge set, run judge methods on it, print the scorecard."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from mitra_eval import data, methods
from mitra_eval.bench import build, card, run

EDITOR = "claude-cli:claude-sonnet-5-5"
JUDGE = "agy:gemini-3.8-flash-low"
SPLITS = ["dev", "test", "trap", "trap-test", "natural", "all"]


def add_parser(sub) -> None:
    b = sub.add_parser("bench", help="benchmark the evaluator itself on a challenge set")
    bs = b.add_subparsers(dest="bench_cmd", required=True)

    p = bs.add_parser("build", help="make or extend a challenge set from a run directory")
    p.add_argument("bench", type=Path)
    p.add_argument("--run", type=Path, required=True, help="run directory with items.jsonl and systems/")
    p.add_argument("--base", required=True, help="the system whose outputs are the base translations")
    p.add_argument("--editor", default=EDITOR, help="model that makes the single edits (not the judge's family)")
    p.add_argument("--test-splits", nargs="*", default=["test"], help="item splits that form the held-out half")
    p.add_argument("--classes", nargs="*", choices=sorted(build.CLASSES))
    p.add_argument("--limit", type=int, help="only the first N items")
    p.add_argument("--jobs", type=int, default=6)

    p = bs.add_parser("add-natural", help="add real output pairs with a known better side (split 'natural')")
    p.add_argument("bench", type=Path)
    p.add_argument("pairs", type=Path, help="JSONL of {item, better_system, worse_system, better, worse}")
    p.add_argument("--run", type=Path, required=True, help="run directory holding the items")
    p.add_argument("--source", default="silver: two judges agree by a clear margin")

    p = bs.add_parser("add-traps", help="add the fluency traps (splits 'trap' and 'trap-test')")
    p.add_argument("bench", type=Path)

    p = bs.add_parser("run", help="run one method with one judge over the challenge set")
    p.add_argument("bench", type=Path)
    p.add_argument("--method", required=True)
    p.add_argument("--judge", default=JUDGE)
    p.add_argument("--split", default="dev", choices=SPLITS)
    p.add_argument("--classes", nargs="*", choices=sorted(build.CLASSES))
    p.add_argument("--limit", type=int, help="only the first N items")
    p.add_argument("--sample", type=int, default=0, help="1 repeats the judgments for the test-retest check")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--dry-run", action="store_true")

    p = bs.add_parser("card", help="scorecard for every result file")
    p.add_argument("bench", type=Path)
    p.add_argument("--split", default="dev", choices=SPLITS)
    p.add_argument("--only", nargs="*", help="result names (method@judge-slug) to include")
    p.add_argument("--boots", type=int, default=500)
    p.add_argument("--ensemble", nargs="+", action="append", default=[],
                   help="also score the z-averaged ensemble of these pointwise results (name or name:signal)")

    p = bs.add_parser("compare", help="paired difference between two results (b - a)")
    p.add_argument("bench", type=Path)
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--split", default="dev", choices=SPLITS)

    p = bs.add_parser("show", help="print challenge rows as word diffs against their base, for review")
    p.add_argument("bench", type=Path)
    p.add_argument("--classes", nargs="*")
    p.add_argument("--split", default="all", choices=SPLITS)
    p.add_argument("--limit", type=int)

    bs.add_parser("methods", help="list the registered judge methods")


def _named(results: dict, name: str) -> tuple[list[dict], str]:
    """`method@judge`, `method@judge:<signal>` or `method@judge:mean<k>` -> (rows, signal)."""
    stem, _, signal = name.partition(":")
    if stem not in results:
        raise SystemExit(f"no result {stem!r}; have {sorted(results)}")
    if signal.startswith("mean") and signal[4:].isdigit():
        return card.averaged(results[stem], int(signal[4:])), "score"
    return results[stem], signal or "score"


def cards(bench: Path, *, split: str, only: list[str] | None = None, boots: int = 500,
          ensembles: list[list[str]] | None = None) -> dict[str, dict]:
    results = card.load_results(bench, split=split)
    groups, expected = card.item_groups(bench), card.expected_cells(bench, split)
    out = {}

    def add(name, rows, signal="score"):
        c = card.scorecard(rows, signal=signal, boots=boots, groups=groups)
        c["coverage"] = c["cells"] / expected if expected else None
        out[name] = c

    for name, rows in results.items():
        if only and name not in only:
            continue
        m = methods.get(name.split("@")[0])
        for signal in (m.signals if m.kind == methods.POINT else ("score",)):
            if m.kind == methods.POINT and not any(r.get(signal) is not None for r in rows):
                continue
            add(name if signal == "score" else f"{name}:{signal}", rows, signal)
        k = 1 + max(r.get("sample", 0) for r in rows)
        if k >= 3:  # repeated judgments exist: also score the mean of the first 3 (and of all, if more)
            for kk in sorted({3, k}):
                avg = card.averaged(rows, kk)
                if avg:
                    add(f"{name}:mean{kk}", avg)
    for names in ensembles or []:
        add("ensemble(" + " + ".join(names) + ")", card.ensemble([_named(results, n) for n in names]))
    return out


def main(a) -> int:
    if a.bench_cmd == "methods":
        for n in methods.names():
            m = methods.get(n)
            print(f"{n:14} {m.kind:9} {m.doc}")
        return 0
    if a.bench_cmd == "build":
        items, systems = data.load_run(a.run)
        if a.base not in systems:
            raise SystemExit(f"unknown base system {a.base!r}; have {sorted(systems)}")
        its = sorted(items.values(), key=lambda it: it["id"])[: a.limit]
        for it in its:
            it["split"] = "test" if it.get("split") in a.test_splits else "dev"
        res = build.build(its, systems[a.base], a.bench, editor=a.editor, base_system=a.base, classes=a.classes,
                          jobs=a.jobs)
        print(json.dumps(res, ensure_ascii=False, indent=1))
        return 0
    if a.bench_cmd == "show":
        items, rows = run.load(a.bench)
        rows = run.select(rows, split=a.split, classes=a.classes, limit=a.limit)
        base = {r["item"]: r["text"] for r in rows if r["class"] == "base"}
        for r in rows:
            if r["class"] == "base":
                print(f"\n##### {r['item']}\nSOURCE: {items[r['item']]['src']}\nBASE: {r['text']}")
            else:
                print(f"--- {r['id']}  ({r.get('what_changed', '')})\n    {build.diff(base[r['item']], r['text'])}")
        return 0
    if a.bench_cmd == "add-traps":
        print(f"added {build.add_traps(a.bench)} trap pairs")
        return 0
    if a.bench_cmd == "add-natural":
        items, _ = data.load_run(a.run)
        print(f"added {build.add_natural(a.bench, data.read_jsonl(a.pairs), items, source=a.source)} pairs")
        return 0
    if a.bench_cmd == "run":
        try:
            ok, bad = run.run(a.bench, a.method, a.judge, split=a.split, classes=a.classes, limit=a.limit,
                              sample=a.sample, jobs=a.jobs, dry_run=a.dry_run)
        except run.QuotaExhausted as e:
            print(str(e), file=sys.stderr)
            return 3
        print(f"{ok} {'to run' if a.dry_run else 'new judgments'}, {bad} failed", file=sys.stderr)
        return 1 if bad else 0
    if a.bench_cmd == "card":
        cs = cards(a.bench, split=a.split, only=a.only, boots=a.boots, ensembles=a.ensemble)
        if not cs:
            raise SystemExit(f"no results under {a.bench / 'results'} for split {a.split}")
        md = card.markdown(cs, f"Evaluator scorecard: {a.bench.name}, split {a.split}")
        if not a.only:  # a filtered view is for reading; only the full card is saved next to the challenge set
            (a.bench / f"scorecard-{a.split}.md").write_text(md, encoding="utf-8")
            (a.bench / f"scorecard-{a.split}.json").write_text(json.dumps(cs, ensure_ascii=False, indent=1))
        print(md)
        return 0
    if a.bench_cmd == "compare":
        results = card.load_results(a.bench, split=a.split)
        (ra, sa), (rb, sb) = _named(results, a.a), _named(results, a.b)
        res = card.compare(ra, rb, signal_a=sa, signal_b=sb, groups=card.item_groups(a.bench))
        print(f"{a.b} minus {a.a}, {res['items']} shared items ({res['cells']} variants), split {a.split}")
        for k in card.HEAD:
            if k in res:
                r = res[k]
                print(f"  {k:12} {r['a']:.3f} -> {r['b']:.3f}  diff {r['diff']:+.3f} "
                      f"[{r['ci'][0]:+.3f}, {r['ci'][1]:+.3f}]  P(b better) {r['p_b_better']:.2f}")
        return 0
    return 2
