#!/usr/bin/env python3
"""Statistical aggregator & report generator for T02 Classical Tibetan benchmark.

Produces `runs/<split>/summary.json` and `runs/<split>/RESULTS.md` containing:
  1. Pointwise quality table per arm (`strict-bdrc-v2`, `atomic-clause-mqm`, `evidence-armed-judge`,
     legacy `bdrc`) with work-clustered 95% bootstrap CIs, major-error counts, severe `<80` counts,
     zero-error counts, and reference `chrF++` (on `mitra-bo-wd`).
  2. 3-Family Bradley-Terry Elo Arena (`analyze_multi_family_arena(anchor_family="openai")`):
     pooled Elo, per-family Elo (`claude`, `gemini`, `openai`), cross-family `r`/`ρ`/concordance,
     Claude-vs-Gemini SPI, neutral-anchor own-family bias, and per-pair win rates + Newton-Raphson
     `logistic_length_control` (`β₀`, `p_β₀`, `longer_win_pct`).
  3. Per-stratum breakdown (`H1`–`H6` on `bo-hard-v1`, `B01`–`B08` on `bo-gen-v1`, collections on `mitra-bo-wd`).
  4. Cost / Calls / Latency / Length Pareto table + Arm B v4.2 tier distribution & divergence breakdown.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PIPELINE_SRC = REPO / "pipeline" / "src"
EVAL_SRC = REPO.parent / "eval" / "src"
for p in (str(PIPELINE_SRC), str(EVAL_SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

from mitra_eval import unsaturate as UNSAT  # noqa: E402

import run_arms as T02_ARMS  # noqa: E402

RUNS_DIR = HERE / "runs"


def clustered_bootstrap_ci(
    rows: list[dict[str, Any]],
    score_key: str = "score",
    *,
    group_key: str = "work",
    boots: int = 500,
    seed: int = 20261201,
) -> tuple[float | None, float | None, float | None]:
    """Mean and work-clustered 95% bootstrap CI `(mean, ci_lo, ci_hi)`."""
    by_group: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        v = r.get(score_key)
        if v is None:
            continue
        by_group[str(r.get(group_key) or r.get("id") or "")].append(float(v))
    all_vals = [v for vs in by_group.values() for v in vs]
    if not all_vals:
        return None, None, None
    mean_v = round(statistics.fmean(all_vals), 2)
    groups = list(by_group.values())
    if len(groups) < 2:
        return mean_v, mean_v, mean_v

    rng = random.Random(seed)
    n_g = len(groups)
    samples: list[float] = []
    for _ in range(boots):
        picked = [groups[rng.randrange(n_g)] for _ in range(n_g)]
        flat = [v for g in picked for v in g]
        samples.append(statistics.fmean(flat))
    samples.sort()
    lo = samples[int(0.025 * (boots - 1))]
    hi = samples[int(0.975 * (boots - 1))]
    return mean_v, round(lo, 2), round(hi, 2)


def _count_major_and_zero_errors(rows: list[dict[str, Any]]) -> tuple[int, int, int]:
    """Return `(major_or_crit_error_count, severe_lt80_count, zero_error_chunks)`."""
    maj = 0
    lt80 = 0
    zero_err = 0
    for r in rows:
        sc = r.get("score")
        if sc is not None and float(sc) < 80.0:
            lt80 += 1
        errs = r.get("errors") or r.get("mqm_errors") or []
        n_maj = sum(
            1
            for e in errs
            if isinstance(e, dict) and str(e.get("severity") or "").lower() in ("major", "critical")
        )
        maj += n_maj
        if len(errs) == 0:
            zero_err += 1
    return maj, lt80, zero_err


def analyze_split(
    split_name: str,
    *,
    config: dict[str, Any] | None = None,
    runs_dir: Path = RUNS_DIR,
    boots: int = 300,
) -> dict[str, Any]:
    """Aggregate all generation, pointwise, pairwise, and reference results for `split_name`."""
    cfg = config or T02_ARMS.load_config()
    split_dir = runs_dir / split_name
    eval_dir = split_dir / "eval"
    pw_dir = split_dir / "pairwise"

    # 1. Generation efficiency & Arm B diagnostics
    gen_summary: dict[str, dict[str, Any]] = {}
    available_arms: list[str] = []
    for p in sorted(split_dir.glob("*.jsonl")):
        if p.name.endswith(".errors.jsonl"):
            continue
        arm = p.stem
        rows = [r for r in T02_ARMS.read_jsonl(p) if r.get("id") and r.get("translation")]
        if not rows:
            continue
        available_arms.append(arm)
        n = len(rows)
        avg_calls = round(sum(float(r.get("calls", 0)) for r in rows) / n, 2)
        opus_calls = round(
            sum(
                sum(cnt for m, cnt in (r.get("calls_by_model") or {}).items() if "opus" in m.lower())
                for r in rows
            )
            / n,
            2,
        )
        avg_sec = round(sum(float(r.get("seconds", 0.0)) for r in rows) / n, 2)
        avg_words = round(sum(float(r.get("words", len(r["translation"].split()))) for r in rows) / n, 1)
        avg_wps = round(sum(float(r.get("words_per_syl", 0.0)) for r in rows) / n, 3)
        cost_nov = round(sum(float(r.get("cost_usd_nov2026", 0.0)) for r in rows), 4)
        cost_dec = round(sum(float(r.get("cost_usd_dec2026", 0.0)) for r in rows), 4)

        arm_info: dict[str, Any] = {
            "n": n,
            "avg_calls": avg_calls,
            "avg_opus_calls": opus_calls,
            "avg_seconds": avg_sec,
            "avg_words": avg_words,
            "avg_words_per_syl": avg_wps,
            "cost_usd_nov2026": cost_nov,
            "cost_usd_dec2026": cost_dec,
        }

        # Arm B specific diagnostics (tiers, reviewer trigger rate, divergences)
        if any(r.get("tier") for r in rows):
            tier_dist: dict[str, int] = defaultdict(int)
            div_cats: dict[str, int] = defaultdict(int)
            rev_ran = 0
            for r in rows:
                if r.get("tier"):
                    tier_dist[r["tier"]] += 1
                if r.get("reviewer_ran"):
                    rev_ran += 1
                for dv in r.get("divergences") or []:
                    div_cats[str(dv.get("category") or "OTHER")] += 1
            arm_info["v42_tiers"] = dict(tier_dist)
            arm_info["v42_reviewer_rate"] = round(rev_ran / n, 3)
            arm_info["v42_divergence_categories"] = dict(div_cats)
        gen_summary[arm] = arm_info

    # 2. Pointwise metrics & per-stratum breakdowns
    pointwise_summary: dict[str, dict[str, dict[str, Any]]] = defaultdict(lambda: defaultdict(dict))
    stratum_summary: dict[str, dict[str, dict[str, float]]] = defaultdict(lambda: defaultdict(dict))
    if eval_dir.exists():
        for p in sorted(eval_dir.glob("pt-*.jsonl")):
            if p.name.endswith(".errors.jsonl"):
                continue
            rows = [r for r in T02_ARMS.read_jsonl(p) if r.get("score") is not None]
            if not rows:
                continue
            method = str(rows[0].get("method") or "unknown")
            judge = str(rows[0].get("judge") or "unknown")
            arm = str(rows[0].get("arm") or "unknown")
            mean_v, lo, hi = clustered_bootstrap_ci(rows, "score", boots=boots)
            maj, lt80, zero_err = _count_major_and_zero_errors(rows)
            pointwise_summary[f"{method}@{judge}"][arm] = {
                "n": len(rows),
                "mean": mean_v,
                "ci_lo": lo,
                "ci_hi": hi,
                "major_errors": maj,
                "severe_lt80": lt80,
                "zero_error_chunks": zero_err,
            }
            by_st: dict[str, list[float]] = defaultdict(list)
            for r in rows:
                by_st[str(r.get("stratum") or "unknown")].append(float(r["score"]))
            for st, vals in by_st.items():
                stratum_summary[f"{method}@{judge}"][st][arm] = round(statistics.fmean(vals), 2)

    # 3. 3-Family Pairwise Arena & Length-Controlled beta0
    raw_by_family: dict[str, list[dict[str, Any]]] = defaultdict(list)
    groups: dict[str, str] = {}
    pair_details: dict[str, dict[str, Any]] = {}
    if pw_dir.exists():
        for p in sorted(pw_dir.glob("*.jsonl")):
            if p.name.endswith(".errors.jsonl"):
                continue
            rows = T02_ARMS.read_jsonl(p)
            if not rows:
                continue
            fam = str(rows[0].get("judge_family") or rows[0].get("judge") or "unknown")
            for r in rows:
                raw_by_family[fam].append(r)
                groups[str(r["item"])] = str(r.get("work") or r["item"])

            # Per-edge head-to-head + length-controlled beta0
            net = UNSAT.net_both_orders(rows, use_margin=False)
            if net:
                sa, sb = net[0]["sys_a"], net[0]["sys_b"]
                jname = str(rows[0].get("judge") or fam)
                wins_b = sum(1 for r in net if r["verdict"] == "b")
                wins_a = sum(1 for r in net if r["verdict"] == "a")
                ties = sum(1 for r in net if r["verdict"] == "tie")
                decided = wins_a + wins_b
                outcomes = [
                    (
                        1 if r["verdict"] == "b" else 0,
                        math.log(max(1, int(r.get("len_b") or 1)) / max(1, int(r.get("len_a") or 1))),
                    )
                    for r in net
                    if r["verdict"] in ("a", "b")
                ]
                lc = UNSAT.logistic_length_control(outcomes)
                pair_details[f"{jname}:{sa}__vs__{sb}"] = {
                    "judge": jname,
                    "sys_a": sa,
                    "sys_b": sb,
                    "n": len(net),
                    "wins_a": wins_a,
                    "wins_b": wins_b,
                    "ties": ties,
                    "win_rate_b_decided": round(wins_b / decided, 4) if decided else None,
                    "order_consistency": round(sum(1 for r in net if r["order_consistent"]) / len(net), 4),
                    "length_control": lc,
                }

    arena: dict[str, Any] | None = None
    if raw_by_family:
        arena_systems = sorted(
            {r["sys_a"] for rs in raw_by_family.values() for r in rs}
            | {r["sys_b"] for rs in raw_by_family.values() for r in rs}
        )
        arena = UNSAT.analyze_multi_family_arena(
            raw_by_family,
            arena_systems,
            system_families=cfg.get("system_families"),
            anchor_family="openai" if "openai" in raw_by_family else None,
            groups=groups,
            boots=boots,
        )

    # 4. Reference metrics (if present)
    ref_path = split_dir / "ref_metrics.json"
    ref_metrics = json.loads(ref_path.read_text(encoding="utf-8")) if ref_path.exists() else {}

    summary = {
        "split": split_name,
        "arms": available_arms,
        "generation": gen_summary,
        "pointwise": {k: dict(v) for k, v in pointwise_summary.items()},
        "strata": {k: {sk: dict(sv) for sk, sv in v.items()} for k, v in stratum_summary.items()},
        "arena": arena,
        "pair_details": pair_details,
        "ref_metrics": ref_metrics,
    }
    (split_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    md = render_results_markdown(summary)
    (split_dir / "RESULTS.md").write_text(md, encoding="utf-8")
    return summary


def render_results_markdown(summary: dict[str, Any]) -> str:
    lines = [f"# T02 Benchmark Results — `{summary['split']}`", ""]

    # Efficiency & Cost Pareto Table
    lines += [
        "## 1. Cost, Calls & Efficiency Pareto",
        "",
        "| Arm | n | Avg Calls | Opus Calls | Avg Sec | Avg Words | Words/Syl | Cost (Nov26) | Cost (Dec26) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, g in summary.get("generation", {}).items():
        lines.append(
            f"| `{arm}` | {g['n']} | {g['avg_calls']:.2f} | {g['avg_opus_calls']:.2f} | "
            f"{g['avg_seconds']:.2f} | {g['avg_words']:.1f} | {g['avg_words_per_syl']:.3f} | "
            f"${g['cost_usd_nov2026']:.4f} | ${g['cost_usd_dec2026']:.4f} |"
        )
    lines.append("")

    # Pointwise Table
    if summary.get("pointwise"):
        lines += ["## 2. Pointwise Judge Scores (Work-Clustered 95% CIs)", ""]
        for mj, arms_map in summary["pointwise"].items():
            lines += [
                f"### `{mj}`",
                "",
                "| Arm | n | Mean (95% CI) | Major/Crit Errs | Severe (`<80`) | Zero-Err Chunks |",
                "|---|---:|---|---:|---:|---:|",
            ]
            for arm, m in sorted(arms_map.items(), key=lambda kv: -(kv[1]["mean"] or 0.0)):
                ci = f"{m['mean']:.2f} [{m['ci_lo']:.2f}, {m['ci_hi']:.2f}]" if m["mean"] is not None else "—"
                lines.append(
                    f"| `{arm}` | {m['n']} | {ci} | {m['major_errors']} | {m['severe_lt80']} | {m['zero_error_chunks']} |"
                )
            lines.append("")

    # 3-Family Bradley-Terry Elo Arena
    arena = summary.get("arena")
    if arena and arena.get("pooled_elo"):
        lines += [
            "## 3. Multi-Family Bradley-Terry Elo Arena",
            "",
            "| Rank | Arm | Pooled Elo (95% CI) | Win Rate | Games |",
            "|---:|---|---:|---:|---:|",
        ]
        for row in arena["pooled_elo"]["table"]:
            ci = f"{row['elo']:.1f} [{row['ci_lo']}, {row['ci_hi']}]"
            wr = f"{100.0 * row['winrate']:.1f}%" if row["winrate"] is not None else "—"
            lines.append(f"| {row['rank']} | `{row['system']}` | {ci} | {wr} | {row['games']} |")
        lines.append("")

    # Per-Pair Head-to-Head + Length Control
    if summary.get("pair_details"):
        lines += [
            "## 4. Pairwise Head-to-Head & Length Control (`β₀`)",
            "",
            "| Judge | Pair (A vs B) | W_B / W_A / T | B Win% (Decided) | Order Cons. | `β₀` (p) | Longer Win% |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
        for _, pd in sorted(summary["pair_details"].items()):
            wr = f"{100.0 * pd['win_rate_b_decided']:.1f}%" if pd["win_rate_b_decided"] is not None else "—"
            lc = pd["length_control"]
            b0 = f"{lc['beta0']:.2f} (p={lc['p_beta0']:.3f})" if lc.get("beta0") is not None else "—"
            lw = f"{100.0 * lc['longer_win_pct']:.1f}%" if lc.get("longer_win_pct") is not None else "—"
            lines.append(
                f"| `{pd['judge']}` | `{pd['sys_a']}` vs `{pd['sys_b']}` | "
                f"{pd['wins_b']}/{pd['wins_a']}/{pd['ties']} | {wr} | {100.0 * pd['order_consistency']:.1f}% | {b0} | {lw} |"
            )
        lines.append("")

    # Reference Metrics
    if summary.get("ref_metrics"):
        lines += ["## 5. Reference Metrics (`chrF++`)", "", "| Arm | n | chrF++ |", "|---|---:|---:|"]
        for arm, rm in sorted(summary["ref_metrics"].items(), key=lambda kv: -kv[1]["chrfpp_mean"]):
            lines.append(f"| `{arm}` | {rm['n']} | {rm['chrfpp_mean']:.2f} |")
        lines.append("")

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Aggregate T02 benchmark results")
    ap.add_argument("--split", required=True)
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    ap.add_argument("--boots", type=int, default=300)
    args = ap.parse_args(argv)

    summary = analyze_split(args.split, runs_dir=args.runs_dir, boots=args.boots)
    print(
        f"[T02-analyze] Wrote {args.runs_dir / args.split / 'summary.json'} & RESULTS.md "
        f"({len(summary['arms'])} arms, {len(summary['pointwise'])} pointwise tracks, "
        f"{len(summary['pair_details'])} pairwise edges)",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
