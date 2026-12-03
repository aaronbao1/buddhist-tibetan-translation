#!/usr/bin/env python3
"""Val A Runner & Summarizer: `bo-v1` Perturbations, Fluency Traps & Natural Quality Pairs."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from _common import HERE as T01_DIR, load_config  # noqa: E402
from mitra_eval import methods  # noqa: E402
from mitra_eval.backends import complete as _complete  # noqa: E402
from mitra_eval.bench import card as bench_card  # noqa: E402
from mitra_eval.bench import run as bench_run  # noqa: E402


def run_val_a(
    bench_dir: Path,
    method_names: list[str],
    judge_specs: list[str],
    splits: list[str],
    *,
    jobs: int = 6,
    complete: Callable = _complete,
    dry_run: bool = False,
) -> dict[str, Any]:
    stats: dict[str, Any] = {}
    for spec in judge_specs:
        for mname in method_names:
            for sp in splits:
                ok, bad = bench_run.run(
                    bench_dir, mname, spec, split=sp, jobs=jobs, complete=complete, dry_run=dry_run
                )
                stats[f"{mname}@{spec}|{sp}"] = {"ok": ok, "bad": bad}
    return stats


def summarize_val_a(
    bench_dir: Path,
    splits: list[str],
    *,
    boots: int = 500,
    out_path: Path | None = None,
) -> dict[str, Any]:
    groups = bench_card.item_groups(bench_dir)
    summary: dict[str, Any] = {"bench_dir": str(bench_dir), "splits": {}}
    for sp in splits:
        results = bench_card.load_results(bench_dir, split=sp)
        expected = bench_card.expected_cells(bench_dir, sp)
        cards: dict[str, Any] = {}
        for name, rows in results.items():
            mname = name.split("@")[0]
            try:
                m = methods.get(mname)
            except KeyError:
                continue
            sigs = m.signals if m.kind == methods.POINT else ("score",)
            for sig in sigs:
                if m.kind == methods.POINT and not any(r.get(sig) is not None for r in rows):
                    continue
                key = name if sig == "score" else f"{name}:{sig}"
                c = bench_card.scorecard(rows, signal=sig, boots=boots, groups=groups)
                c["coverage"] = round(c["cells"] / expected, 4) if expected else None
                cards[key] = c
        summary["splits"][sp] = cards
    dest = out_path or (T01_DIR / "runs" / "val-a" / "summary.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    cfg = load_config()
    ap = argparse.ArgumentParser(description="Run & summarize T-EvalVal Val A (bo-v1).")
    ap.add_argument("--bench", type=Path, default=T01_DIR / "bench" / "bo-v1")
    ap.add_argument("--methods", nargs="+",
                    default=cfg["methods"]["pointwise_cold"] + cfg["methods"]["pairwise"])
    ap.add_argument("--judges", nargs="+",
                    default=[cfg["judges"]["claude"], cfg["judges"]["gemini"], cfg["judges"]["openai"]])
    ap.add_argument("--splits", nargs="+", default=["dev", "trap", "natural"])
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--boots", type=int, default=500)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--summarize-only", action="store_true")
    args = ap.parse_args()

    if not args.summarize_only:
        run_val_a(args.bench, args.methods, args.judges, args.splits, jobs=args.jobs, dry_run=args.dry_run)
    if not args.dry_run:
        summary = summarize_val_a(args.bench, args.splits, boots=args.boots)
        print("\n=== T-EvalVal Val A SUMMARY ===")
        for sp, cards in summary["splits"].items():
            print(f"--- split: {sp} ---")
            for k, c in cards.items():
                print(
                    f"  {k:52s} items={c['items']} cov={c.get('coverage')} "
                    f"sens={c.get('sensitivity')} fa={c.get('false_alarm')} "
                    f"J={c.get('youden')} inj={c.get('injection_ok')}"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
