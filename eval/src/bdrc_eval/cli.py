"""bdrc-eval: Gregory Forgues's BDRC judge (benchmark v1 prompt) on a run directory. See docs/research/forgues.md.

  bdrc-eval judge  runs/e12-zh-test --judge agy:gemini-3.8-flash-low [--limit 8] [--blind] [--dry-run]
  bdrc-eval report runs/e12-zh-test --judges agy:gemini-3.8-flash-low [<second judge>] [--method v1]

The run directory is the one `meval` uses: items.jsonl {id, lang, src, ...} and systems/<name>.jsonl {id, hyp}.
The judge sees the source and one candidate. It never sees the reference or any context.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from bdrc_eval import judge, run
from mitra_eval import data

DEFAULT_JUDGE = "agy:gemini-3.8-flash-low"  # the only available backend measured at zero thinking tokens


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bdrc-eval", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("judge", help="one judgment per (item, system)")
    p.add_argument("run", type=Path)
    p.add_argument("--judge", default=DEFAULT_JUDGE)
    p.add_argument("--systems", nargs="*")
    p.add_argument("--limit", type=int, help="only the first N items")
    p.add_argument("--jobs", type=int, default=4)
    p.add_argument("--blind", action="store_true", help="drop the metadata block that names the system")
    p.add_argument("--parse", choices=judge.PARSE_MODES, default="extract_single_object")
    p.add_argument("--dry-run", action="store_true")

    p = sub.add_parser("report", help="per-system table from one or more judges")
    p.add_argument("run", type=Path)
    p.add_argument("--judges", nargs="+", default=[DEFAULT_JUDGE])
    p.add_argument("--method", choices=["v1", "v1.1"], default="v1.1")
    p.add_argument("--blind", action="store_true", help="report the blind rows instead of the unblinded ones")

    a = ap.parse_args(argv)
    items, systems = data.load_run(a.run)

    if a.cmd == "judge":
        if a.systems:
            missing = set(a.systems) - set(systems)
            if missing:
                raise SystemExit(f"unknown systems: {sorted(missing)}; have {sorted(systems)}")
            systems = {s: systems[s] for s in a.systems}
        ids = sorted(items)[: a.limit]
        if a.dry_run:
            print(f"{len(run.plan(items, systems, ids))} calls")
            return 0
        out = data.judge_dir(a.run, a.judge) / run.FILE
        ok, bad = run.run(items, systems, ids, a.judge, out, blind=a.blind, parse_mode=a.parse, jobs=a.jobs)
        print(f"{ok} new judgments, {bad} failed", file=sys.stderr)
        return 1 if bad else 0

    rows = []
    for j in a.judges:
        f = data.judge_dir(a.run, j) / run.FILE
        if not f.exists():
            raise SystemExit(f"{f} missing: run `bdrc-eval judge {a.run} --judge {j}` first")
        rows += [r for r in data.read_jsonl(f) if r.get("blind", False) == a.blind]
    table = run.report(rows, method=a.method)
    name = "bdrc-report" + ("-blind" if a.blind else "")
    target = data.judge_dir(a.run, a.judges[0]) if len(a.judges) == 1 else a.run
    (target / f"{name}.json").write_text(json.dumps({"judges": a.judges, "method": a.method, "table": table},
                                                     ensure_ascii=False, indent=1))
    md = run.markdown(table, f"BDRC judge ({a.method} aggregation), judges: {', '.join(a.judges)}")
    (target / f"{name}.md").write_text(md)
    print(md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
