"""meval: LLM-as-a-judge MT evaluation, following Sebastian Nehrdich's recipe (see docs/design.md).

  meval import-e12 --cw ../chinese-workflow --lang zh --split test runs/e12-zh-test
  meval select runs/e12-zh-test -n 48
  meval score  runs/e12-zh-test --judge agy:gemini-3.8-flash-low [--mqm] [--selected]
  meval arena  runs/e12-zh-test --judge claude-cli:claude-opus-5-5 [--orders both|random]
  meval elo    runs/e12-zh-test --judge claude-cli:claude-opus-5-5
  meval agree  runs/e12-zh-test --judges agy:gemini-3.8-flash-low claude-cli:claude-opus-5-5

Benchmarking the evaluator itself (docs/benchmark.md):

  meval bench build   bench/zh-v1 --run runs/e12-zh-all --base baseline@opus
  meval bench run     bench/zh-v1 --method da --judge agy:gemini-3.8-flash-low [--split dev]
  meval bench card    bench/zh-v1 [--split dev]
  meval bench compare bench/zh-v1 da@agy_gemini-3.8-flash-low mqm@agy_gemini-3.8-flash-low
  meval bench methods

The evaluator as a fitness function for harnesses, optimizers and agents (api.py, harness.py):

  meval split       runs/e12-zh-all [--seed 0] [--fractions train=.3 val=.3 test=.4]
  meval source-view runs/e12-zh-all train-src.jsonl --split train
  meval score-one   runs/e12-zh-all --item <id> --hyp-file out.txt [--split train] --json
  meval compare     runs/e12-zh-all --candidate <system> --baseline <system> [--split test] [--json]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from mitra_eval import data, harness_cli, prompts, run, select
from mitra_eval.bench import cli as bench_cli

DEFAULT_JUDGES = ["agy:gemini-3.8-flash-low", "claude-cli:claude-opus-5-5"]


def _selected(rundir: Path, items: dict, use: bool) -> list[str]:
    p = rundir / "selected.json"
    if use:
        if not p.exists():
            raise SystemExit(f"{p} missing: run `meval select {rundir}` first")
        return [x["id"] for x in json.loads(p.read_text())["items"]]
    return sorted(items)


def _systems(systems: dict, only: list[str] | None) -> dict:
    if not only:
        return systems
    missing = set(only) - set(systems)
    if missing:
        raise SystemExit(f"unknown systems: {sorted(missing)}; have {sorted(systems)}")
    return {s: systems[s] for s in only}


def _md_board(lb: dict, title: str) -> str:
    out = [f"# {title}", "",
           f"{lb['comparisons']} comparisons over {lb['items']} items. Tie rate {lb['tie_rate']}, "
           f"first-position win rate {lb['first_position_winrate']}, order consistency {lb['order_consistency']}.",
           "", "| # | system | Elo | 95% CI | win rate | games | mean pairwise score |", "|---|---|---|---|---|---|---|"]
    for r in lb["board"]:
        ci = f"{r['ci_lo']:.0f}–{r['ci_hi']:.0f}" if r["ci_lo"] is not None else "–"
        out.append(f"| {r['rank']} | {r['system']} | {r['elo']:.0f} | {ci} | {r['winrate']} | {r['games']} | "
                   f"{r['pairwise_mean']} |")
    for lg, rows in lb["per_lang"].items():
        out += ["", f"## {lg}", "", "| system | Elo | 95% CI |", "|---|---|---|"]
        for r in sorted(rows.values(), key=lambda r: -r["elo"]):
            ci = f"{r['ci_lo']:.0f}–{r['ci_hi']:.0f}" if r["ci_lo"] is not None else "–"
            out.append(f"| {r['system']} | {r['elo']:.0f} | {ci} |")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="meval", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("import-e12", help="import chinese-workflow E12 chunk runs")
    p.add_argument("out", type=Path)
    p.add_argument("--cw", type=Path, required=True, help="chinese-workflow checkout")
    p.add_argument("--lang", default="zh", choices=["zh", "bo"])
    p.add_argument("--split", default="test", help="one E12 split, or several joined by commas")
    p.add_argument("--arms", nargs="*", help="only these arm@model directories")

    p = sub.add_parser("import-mitra-zh", help="import MITRA-zh-eval zh2en_with_ids.tsv as items")
    p.add_argument("out", type=Path)
    p.add_argument("--tsv", type=Path, required=True)
    p.add_argument("--block", action="store_true", help="paragraph blocks instead of sentences")

    p = sub.add_parser("select", help="pick discriminative items (no model calls)")
    p.add_argument("run", type=Path)
    p.add_argument("-n", type=int, default=100)

    for name in ("score", "arena"):
        p = sub.add_parser(name, help="absolute 1-100 scores" if name == "score" else "pairwise round robin")
        p.add_argument("run", type=Path)
        p.add_argument("--judge", default=DEFAULT_JUDGES[0])
        p.add_argument("--systems", nargs="*")
        p.add_argument("--selected", action="store_true", help="only items in selected.json")
        p.add_argument("--limit", type=int, help="only the first N items (smoke tests)")
        p.add_argument("--jobs", type=int, default=4)
        p.add_argument("--dry-run", action="store_true")
        if name == "score":
            p.add_argument("--mqm", action="store_true", help="MQM error annotation + score in one call")
        else:
            p.add_argument("--orders", choices=["both", "random"], default="both")

    p = sub.add_parser("elo", help="Bradley-Terry Elo leaderboard from arena verdicts")
    p.add_argument("run", type=Path)
    p.add_argument("--judge", default=DEFAULT_JUDGES[0])
    p.add_argument("--systems", nargs="*")
    p.add_argument("--boots", type=int, default=200)

    p = sub.add_parser("agree", help="agreement between two judges' arena verdicts")
    p.add_argument("run", type=Path)
    p.add_argument("--judges", nargs=2, default=DEFAULT_JUDGES)

    bench_cli.add_parser(sub)
    harness_cli.add_parser(sub)

    a = ap.parse_args(argv)

    if a.cmd == "bench":
        return bench_cli.main(a)
    if a.cmd in harness_cli.COMMANDS:
        return harness_cli.main(a)
    if a.cmd == "import-e12":
        print(json.dumps(data.import_e12(a.cw, a.out, lang=a.lang, split=a.split, arms=a.arms), indent=1))
        return 0
    if a.cmd == "import-mitra-zh":
        print(json.dumps(data.import_mitra_zh(a.tsv, a.out, block=a.block)))
        return 0

    items, systems = data.load_run(a.run)

    if a.cmd == "select":
        picked = select.select(items, systems, a.n)
        (a.run / "selected.json").write_text(json.dumps(
            {"n": len(picked), "systems": sorted(systems), "items": picked}, ensure_ascii=False, indent=1))
        print(f"selected {len(picked)} items -> {a.run / 'selected.json'}")
        return 0

    if a.cmd in ("score", "arena"):
        systems = _systems(systems, a.systems)
        ids = _selected(a.run, items, a.selected)[: a.limit]
        jd = data.judge_dir(a.run, a.judge)
        if a.cmd == "score":
            out = jd / ("scores-mqm.jsonl" if a.mqm else "scores.jsonl")
            if a.dry_run:
                print(f"{sum(1 for s in systems for i in ids if systems[s].get(i))} calls")
                return 0
            ok, bad = run.score(items, systems, a.judge, out, ids=ids, mqm=a.mqm, jobs=a.jobs)
            rows = [r for r in data.read_jsonl(out) if r["system"] in systems and r["item"] in set(ids)]
            table = run.score_table(rows)
            (jd / ("scores-mqm-summary.json" if a.mqm else "scores-summary.json")).write_text(json.dumps(table, indent=1))
            for r in table:
                print(f"{r['mean']:6.2f}  [{r['ci_lo']:.2f}, {r['ci_hi']:.2f}]  n={r['n']:<4} {r['system']}")
        else:
            out = jd / "arena.jsonl"
            if a.dry_run:
                print(f"{len(run.plan(ids, systems, orders=a.orders))} calls")
                return 0
            ok, bad = run.arena(items, systems, ids, a.judge, out, orders=a.orders, jobs=a.jobs)
        print(f"{ok} new judgments, {bad} failed; prompt version {prompts.version()}", file=sys.stderr)
        return 1 if bad else 0

    if a.cmd == "elo":
        jd = data.judge_dir(a.run, a.judge)
        rows = data.read_jsonl(jd / "arena.jsonl")
        lb = run.leaderboard(rows, boots=a.boots, systems=set(a.systems) if a.systems else None)
        (jd / "leaderboard.json").write_text(json.dumps(lb, ensure_ascii=False, indent=1))
        md = _md_board(lb, f"Arena Elo, judge {a.judge}")
        (jd / "leaderboard.md").write_text(md)
        print(md)
        return 0

    if a.cmd == "agree":
        r1, r2 = (data.read_jsonl(data.judge_dir(a.run, j) / "arena.jsonl") for j in a.judges)
        ag = run.agreement(r1, r2)
        ag["judges"] = a.judges
        (a.run / "agreement.json").write_text(json.dumps(ag, indent=1))
        print(json.dumps(ag, indent=1))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
