"""`meval split | source-view | score-one | compare`: the evaluator for callers that are not Python.

A harness in another language, or a Claude Code subagent hill-climbing a prompt, needs two calls: score one
translation, and compare two registered systems. Both print JSON (a `Verdict` / `Comparison` from api.py) and exit
non-zero when the judge is unavailable, so a failure can never be read as a score. `source-view` writes the file
such a caller may see; the references stay in the run directory with the evaluator.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

from mitra_eval import api, backends, data, harness

COMMANDS = ("split", "source-view", "score-one", "compare")
COMPLETE = backends.complete  # looked up at call time, so tests can swap in a fake


def add_parser(sub) -> None:
    p = sub.add_parser("split", help="write splits.json, dividing items by work (group)")
    p.add_argument("run", type=Path)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--fractions", nargs="+", metavar="NAME=FRACTION", help="default: train=.3 val=.3 test=.4")
    p.add_argument("--from-field", metavar="FIELD", help="keep the split each item already carries in this "
                   "items.jsonl field (e.g. `split` after `meval import-e12 --split dev,val,test`)")
    p.add_argument("--force", action="store_true", help="replace an existing splits.json")

    p = sub.add_parser("source-view", help="write {id, lang, src, ctx} rows: the file to give an agent or harness")
    p.add_argument("run", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--split")

    p = sub.add_parser("score-one", help="judge one translation of one item; prints the Verdict")
    p.add_argument("run", type=Path)
    p.add_argument("--item", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--hyp-file", help="file holding the translation ('-' for stdin)")
    g.add_argument("--hyp", help="the translation itself")
    p.add_argument("--method", default=api.DEFAULT_METHOD)

    p = sub.add_parser("compare", help="paired pairwise test of one registered system against another")
    p.add_argument("run", type=Path)
    p.add_argument("--candidate", required=True)
    p.add_argument("--baseline", required=True)
    p.add_argument("--pair-method", default=api.DEFAULT_PAIR_METHOD)
    p.add_argument("--orders", choices=["both", "random"], default="both")
    p.add_argument("--limit", type=int, help="only the first N items")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--skip-failures", action="store_true",
                   help="leave out (and report) items the judge gives no valid verdict for, instead of stopping")

    for name in ("score-one", "compare"):
        p = sub.choices[name]
        p.add_argument("--judge", default=api.DEFAULT_JUDGE)
        p.add_argument("--split", help="only items of this split (splits.json)")
        p.add_argument("--ledger", type=Path, help="append the result to this JSONL")
        p.add_argument("--json", action="store_true", help="print JSON instead of a one-line summary")


def _evaluator(a, **kw) -> api.Evaluator:
    try:
        return api.Evaluator.from_run(a.run, split=a.split, judge=a.judge, ledger=a.ledger, complete=COMPLETE, **kw)
    except (FileNotFoundError, KeyError) as e:
        raise SystemExit(str(e.args[0])) from e


def main(a) -> int:
    if a.cmd == "split":
        try:
            fr = {k: float(v) for k, _, v in (f.partition("=") for f in a.fractions or [])} or None
            sp = (harness.splits_from_field(a.run, a.from_field, force=a.force) if a.from_field
                  else harness.make_splits(a.run, fractions=fr, seed=a.seed, force=a.force))
        except (FileExistsError, ValueError) as e:
            raise SystemExit(str(e)) from e
        print(json.dumps({k: len(v) for k, v in sp.items()}))
        return 0
    if a.cmd == "source-view":
        n = harness.source_view(a.run, a.out, split=a.split)
        print(f"{n} items -> {a.out}")
        return 0
    try:
        if a.cmd == "score-one":
            ev = _evaluator(a, method=a.method)
            if a.item not in ev.items:
                raise SystemExit(f"item {a.item!r} is not in {'split ' + a.split if a.split else str(a.run)}")
            hyp = a.hyp if a.hyp is not None else (
                sys.stdin.read() if a.hyp_file == "-" else Path(a.hyp_file).read_text(encoding="utf-8"))
            v = ev.score(a.item, hyp)
            print(json.dumps(asdict(v), ensure_ascii=False) if a.json else f"{v.score:.4f}  {v.feedback}")
            return 0
        if a.cmd == "compare":
            ev = _evaluator(a, pair_method=a.pair_method, jobs=a.jobs)
            _, systems = data.load_run(a.run)
            for s in (a.candidate, a.baseline):
                if s not in systems:
                    raise SystemExit(f"unknown system {s!r}; have {sorted(systems)}")
            cand, base = systems[a.candidate], systems[a.baseline]
            ids = [i for i in ev.items if i in cand and i in base]
            skipped, ids = len(ev.items) - len(ids), ids[: a.limit]
            c = ev.compare(ids, [cand[i] for i in ids], [base[i] for i in ids], orders=a.orders,
                           skip_failures=a.skip_failures)
            if a.json:
                print(json.dumps({"candidate": a.candidate, "baseline": a.baseline, "skipped": skipped, **asdict(c)},
                                 ensure_ascii=False))
            else:
                print(f"{a.candidate} vs {a.baseline}: {c.summary()}"
                      + (f"; {skipped} items lack one of the systems" if skipped else ""))
            return 0
    except api.JudgeUnavailable as e:
        raise SystemExit(f"judge unavailable: {e}") from e
    return 2
