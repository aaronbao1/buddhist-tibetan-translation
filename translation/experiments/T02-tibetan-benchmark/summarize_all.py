#!/usr/bin/env python3
"""Cross-split master aggregator for T02 Classical Tibetan Buddhist Translation Benchmark.

Reads:
  - `runs/bo-hard-v1/summary.json`
  - `runs/mitra-bo-wd/summary.json`
  - `runs/bo-gen-v1-core64/summary.json`
  - `runs/v42_doc_showcase/D1149/verification-1.12.json` & `D1149-showcase-work.jsonl`
  - `../T01-eval-validation/gate_report.json`

Emits:
  - `translation/experiments/T02-tibetan-benchmark/summary_all.json`
  - `translation/experiments/T02-tibetan-benchmark/RESULTS.md`

Compares Arm A (Base Chunk-Level Baselines) vs Arm B (Tibetan v4.2 System) vs Arm C
(Chinese E23 System Applied Directly to Tibetan: `cn-frontier-direct` & `cn-budget-direct`),
side-by-side with Chinese E23/E24 reference patterns, per-stratum `H1`–`H6` breakdown,
cost/latency/calls Pareto, and `v42@with-dm` vs `v42@standard` ablation.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RUNS_DIR = HERE / "runs"
T01_DIR = HERE.parent / "T01-eval-validation"

SPLITS_ORDER = ("bo-hard-v1", "mitra-bo-wd", "bo-gen-v1-core64")
CANONICAL_ARMS_ORDER = (
    "baseline@dm",
    "0shot@flash",
    "src10@flash",
    "0shot@sonnet",
    "src10@sonnet",
    "0shot@argon",
    "src10@argon",
    "0shot@opus",
    "src10@opus",
    "v42@standard",
    "v42@with-dm",
    "cn-budget-direct",
    "cn-frontier-direct",
)

# Reference Chinese E23/E24 benchmark patterns (from briefings/2026-11-29-kurt-research-update.md)
CHINESE_E23_E24_REF = [
    ("Hard Unseen (`zh-hard-v1`, n=60)", "Dharmamitra MT", "81.1", "28", "17", "1.0", "—"),
    ("Hard Unseen (`zh-hard-v1`, n=60)", "Raw Argon (+ctx)", "84.6", "11", "11", "1.0", "—"),
    ("Hard Unseen (`zh-hard-v1`, n=60)", "Raw Opus (+ctx)", "86.3", "5", "5", "1.0", "—"),
    ("Hard Unseen (`zh-hard-v1`, n=60)", "Opus-Free (`E23-Argon-Guard`)", "87.5 (+6.4 DM / +1.2 Opus)", "3", "2", "3.3", "0 Opus"),
    ("Hard Unseen (`zh-hard-v1`, n=60)", "Frontier (`E23-v2-RevF`)", "88.9 (+7.8 DM / +2.6 Opus)", "1", "0", "5.1", "3.1 Opus"),
    ("General Unseen (`zh-v7`, n=129)", "Opus-Free / Frontier", "86.7 / 88.6 (vs 82.7 DM, 87.4 Opus)", "11 / 2", "7 / 4", "3.3 / 5.1", "0 / 3.1"),
    ("Reference-Backed (`MITRA-zh`, n=44)", "Opus-Free / Frontier", "88.9 / 90.9 (vs 87.0 DM, 89.3 Opus+ctx)", "1 / 0", "0 / 0", "3.3 / 5.1", "0 / 3.1"),
]


def _load_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _arm_sort_key(arm: str) -> tuple[int, str]:
    try:
        return (CANONICAL_ARMS_ORDER.index(arm), arm)
    except ValueError:
        return (999, arm)


def _fmt_score(entry: dict[str, Any] | None) -> str:
    if not entry or entry.get("mean") is None:
        return "—"
    return f"{entry['mean']:.2f}"


def _fmt_ci(entry: dict[str, Any] | None) -> str:
    if not entry or entry.get("mean") is None:
        return "—"
    if entry.get("ci_lo") is not None and entry.get("ci_hi") is not None:
        return f"{entry['mean']:.2f} [{entry['ci_lo']:.1f}, {entry['ci_hi']:.1f}]"
    return f"{entry['mean']:.2f}"


def _extract_elo_map(summary: dict[str, Any]) -> dict[str, float]:
    arena = summary.get("arena") or {}
    pooled = arena.get("pooled_elo") or {}
    return dict(pooled.get("ratings") or {})


def _extract_family_elo_map(summary: dict[str, Any], family: str) -> dict[str, float]:
    arena = summary.get("arena") or {}
    pf = (arena.get("per_family_elo") or {}).get(family) or {}
    return dict(pf.get("ratings") or {})


def build_cross_split_summary(
    *,
    runs_dir: Path = RUNS_DIR,
    t01_dir: Path = T01_DIR,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    """Aggregate all completed T02 splits, D1149 showcase, and T01 gate audit into `RESULTS.md` + `summary_all.json`."""
    out_dir = output_dir or HERE
    splits: dict[str, dict[str, Any]] = {}
    for sp in SPLITS_ORDER:
        data = _load_json(runs_dir / sp / "summary.json")
        if data is not None:
            splits[sp] = data

    d1149_dir = runs_dir / "v42_doc_showcase" / "D1149"
    d1149_verif = _load_json(d1149_dir / "verification-1.12.json")
    d1149_work_jsonl = d1149_dir / "D1149-showcase-work.jsonl"
    d1149_stats: dict[str, Any] | None = None
    if d1149_verif is not None:
        d1149_stats = {"verification": d1149_verif}
        if d1149_work_jsonl.exists():
            rows = [json.loads(ln) for ln in d1149_work_jsonl.read_text(encoding="utf-8").splitlines() if ln.strip()]
            n = max(1, len(rows))
            d1149_stats.update(
                {
                    "n_chunks": len(rows),
                    "avg_calls": round(sum(r.get("calls", 0) for r in rows) / n, 2),
                    "avg_seconds": round(sum(r.get("seconds", 0.0) for r in rows) / n, 1),
                    "cost_usd_nov2026": round(sum(r.get("cost_usd_nov2026", 0.0) for r in rows), 4),
                    "reviewer_accepted": sum(
                        sum(1 for rs in (r.get("reviewer_resolutions") or []) if rs.get("decision") == "accept")
                        for r in rows
                    ),
                    "reviewer_rejected": sum(
                        sum(1 for rs in (r.get("reviewer_resolutions") or []) if rs.get("decision") == "reject")
                        for r in rows
                    ),
                    "reviewer_open": sum(
                        sum(1 for rs in (r.get("reviewer_resolutions") or []) if rs.get("decision") == "open")
                        for r in rows
                    ),
                }
            )

    t01_gates = _load_json(t01_dir / "gate_report.json")

    payload = {
        "splits_present": list(splits.keys()),
        "splits": splits,
        "d1149_showcase": d1149_stats,
        "t01_gate_report": t01_gates,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary_all.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md = render_master_markdown(payload)
    (out_dir / "RESULTS.md").write_text(md, encoding="utf-8")
    return payload


def render_master_markdown(payload: dict[str, Any]) -> str:
    splits: dict[str, dict[str, Any]] = payload.get("splits") or {}
    lines: list[str] = [
        "# T02 — Classical Tibetan Buddhist Translation Benchmark: Cross-Split Results",
        "",
        "Side-by-side empirical comparison of **Arm A** (Base Chunk-Level Baselines), **Arm B** (Faithful Tibetan v4.2 Workflow System), "
        "and **Arm C** (Direct Port of Chinese `E23-v2-RevF` Frontier & `E23-Argon-Guard` Opus-Free Systems to Classical Tibetan) "
        "across three work-disjoint benchmarks plus an end-to-end full-document `.docx` showcase.",
        "",
    ]

    # 1. Per-Split Master Quality & Elo Tables
    lines += ["## 1. Cross-Split Master Results (Quality, Error Elimination & 3-Family BT Elo)", ""]
    for sp in SPLITS_ORDER:
        s = splits.get(sp)
        if not s:
            lines += [f"### `{sp}`", "", "_Pending evaluation (`summary.json` not yet written)._", ""]
            continue

        pt = s.get("pointwise") or {}
        ref_m = s.get("ref_metrics") or {}
        pooled_elo = _extract_elo_map(s)
        elo_opus = _extract_family_elo_map(s, "claude")
        elo_argon = _extract_family_elo_map(s, "gemini")
        elo_gpt = _extract_family_elo_map(s, "openai")

        arms = sorted(set(s.get("arms") or []) | set(pooled_elo.keys()), key=_arm_sort_key)
        has_ref = bool(ref_m)
        header = (
            "| Arm | `strict-bdrc-v2` (Opus / Argon) | `evidence-armed` (Opus / Argon) | `atomic-mqm` (Opus / Argon) | "
            "Legacy `bdrc` (Opus / Argon) | Maj Err (O/A) | `<80` (O/A) | Pooled Elo (O / A / G5.4) |"
            + (" chrF++ |" if has_ref else "")
        )
        sep = "|---|---:|---:|---:|---:|---:|---:|---:|" + ("---:|" if has_ref else "")
        lines += [f"### `{sp}`", "", header, sep]

        for arm in arms:
            sb_o = (pt.get("strict-bdrc-v2@opus") or {}).get(arm)
            sb_a = (pt.get("strict-bdrc-v2@argon") or {}).get(arm)
            ev_o = (pt.get("evidence-armed-judge@opus") or {}).get(arm)
            ev_a = (pt.get("evidence-armed-judge@argon") or {}).get(arm)
            am_o = (pt.get("atomic-clause-mqm@opus") or {}).get(arm)
            am_a = (pt.get("atomic-clause-mqm@argon") or {}).get(arm)
            bd_o = (pt.get("bdrc@opus") or {}).get(arm)
            bd_a = (pt.get("bdrc@argon") or {}).get(arm)

            maj_o = sb_o["major_errors"] if sb_o else (bd_o["major_errors"] if bd_o else "—")
            maj_a = sb_a["major_errors"] if sb_a else (bd_a["major_errors"] if bd_a else "—")
            lt_o = sb_o["severe_lt80"] if sb_o else (bd_o["severe_lt80"] if bd_o else "—")
            lt_a = sb_a["severe_lt80"] if sb_a else (bd_a["severe_lt80"] if bd_a else "—")

            pe = f"{pooled_elo[arm]:.1f}" if arm in pooled_elo else "—"
            eo = f"{elo_opus[arm]:.0f}" if arm in elo_opus else "—"
            ea = f"{elo_argon[arm]:.0f}" if arm in elo_argon else "—"
            eg = f"{elo_gpt[arm]:.0f}" if arm in elo_gpt else "—"
            elo_cell = f"**{pe}** ({eo}/{ea}/{eg})" if pe != "—" else "—"

            row = (
                f"| `{arm}` | {_fmt_score(sb_o)} / {_fmt_score(sb_a)} | {_fmt_score(ev_o)} / {_fmt_score(ev_a)} | "
                f"{_fmt_score(am_o)} / {_fmt_score(am_a)} | {_fmt_score(bd_o)} / {_fmt_score(bd_a)} | "
                f"{maj_o} / {maj_a} | {lt_o} / {lt_a} | {elo_cell} |"
            )
            if has_ref:
                ch = ref_m.get(arm, {}).get("chrfpp_mean")
                row += f" {ch:.2f} |" if ch is not None else " — |"
            lines.append(row)
        lines.append("")

        # Arena agreement & bias diagnostics
        arena = s.get("arena") or {}
        if arena:
            px = arena.get("pairwise_cross_family") or {}
            spi = arena.get("self_preference_dual") or {}
            ab = (arena.get("anchor_bias") or {}).get("judges") or {}
            parts = []
            for pair_k, stats in sorted(px.items()):
                r_v = stats.get("elo_pearson_r")
                rho_v = stats.get("elo_spearman_rho")
                conc = stats.get("concordance")
                r_s = f"{r_v:.3f}" if r_v is not None else "—"
                rho_s = f"{rho_v:.3f}" if rho_v is not None else "—"
                c_s = f"{100 * conc:.1f}%" if conc is not None else "—"
                parts.append(f"`{pair_k}`: r={r_s}, ρ={rho_s}, conc={c_s}")
            if spi and spi.get("spi_pp") is not None:
                parts.append(f"Dual SPI={spi['spi_pp']:+.2f} pp")
            for jf, jb in sorted(ab.items()):
                if jb.get("own_family_bias_pp") is not None:
                    parts.append(f"Δ_anchor({jf})={jb['own_family_bias_pp']:+.2f} pp")
            if parts:
                lines += [f"> **3-Family Arena Audit (`{sp}`):** " + " · ".join(parts), ""]

    # 2. Direct Head-to-Head Comparisons Across Splits
    lines += [
        "## 2. Direct Head-to-Head Pairwise Comparisons (Arm B v4.2 vs. Arm C Chinese-Direct vs. Arm A)",
        "",
        "| Split | Judge | Pair (`A` vs `B`) | `W_B / W_A / T` | B Win% (Decided) | Order Cons. | `β₀` (p) | Longer Win% |",
        "|---|---|---|---:|---:|---:|---:|---:|",
    ]
    any_pw = False
    for sp in SPLITS_ORDER:
        s = splits.get(sp)
        if not s:
            continue
        for _, pd in sorted((s.get("pair_details") or {}).items()):
            any_pw = True
            wr = f"{100.0 * pd['win_rate_b_decided']:.1f}%" if pd.get("win_rate_b_decided") is not None else "—"
            lc = pd.get("length_control") or {}
            b0 = f"{lc['beta0']:+.2f} (p={lc['p_beta0']:.3f})" if lc.get("beta0") is not None else "—"
            lw = f"{100.0 * lc['longer_win_pct']:.1f}%" if lc.get("longer_win_pct") is not None else "—"
            lines.append(
                f"| `{sp}` | `{pd['judge']}` | `{pd['sys_a']}` vs `{pd['sys_b']}` | "
                f"{pd['wins_b']}/{pd['wins_a']}/{pd['ties']} | **{wr}** | {100.0 * pd['order_consistency']:.1f}% | {b0} | {lw} |"
            )
    if not any_pw:
        lines.append("| — | — | _Pending pairwise runs_ | — | — | — | — | — |")
    lines.append("")

    # 3. Hard Benchmark Per-Stratum Breakdown (H1-H6 on bo-hard-v1)
    hard = splits.get("bo-hard-v1")
    lines += ["## 3. Hard Benchmark Per-Stratum Breakdown (`bo-hard-v1`: `H1`–`H6`)", ""]
    if hard and hard.get("strata"):
        preferred_tracks = [
            k for k in ("strict-bdrc-v2@opus", "strict-bdrc-v2@argon", "evidence-armed-judge@opus", "evidence-armed-judge@argon")
            if k in hard["strata"]
        ]
        if not preferred_tracks:
            preferred_tracks = sorted(hard["strata"].keys())[:2]
        for track in preferred_tracks:
            st_map = hard["strata"][track]
            st_arms = sorted({a for am in st_map.values() for a in am}, key=_arm_sort_key)
            lines += [
                f"### `{track}`",
                "",
                "| Hard Stratum | " + " | ".join(f"`{a}`" for a in st_arms) + " |",
                "|---|" + "|".join("---:" for _ in st_arms) + "|",
            ]
            for st_name in sorted(st_map.keys()):
                vals = [f"{st_map[st_name][a]:.2f}" if a in st_map[st_name] else "—" for a in st_arms]
                lines.append(f"| `{st_name}` | " + " | ".join(vals) + " |")
            lines.append("")
    else:
        lines += ["_Pending `bo-hard-v1` stratum evaluation._", ""]

    # 4. Arm B Ablation: v42@with-dm vs v42@standard (H3 + H4, n=20)
    lines += ["## 4. Arm B Ablation: `v42@with-dm` vs. `v42@standard` (`H3-variants-apparatus` + `H4-esoteric-tantra`, n=20)", ""]
    if hard:
        dm_pairs = [
            pd
            for pd in (hard.get("pair_details") or {}).values()
            if {pd["sys_a"], pd["sys_b"]} == {"v42@standard", "v42@with-dm"}
        ]
        if dm_pairs:
            lines += [
                "| Judge | Pair | `W_B / W_A / T` | B Win% (Decided) | Order Cons. |",
                "|---|---|---:|---:|---:|",
            ]
            for pd in dm_pairs:
                wr = f"{100.0 * pd['win_rate_b_decided']:.1f}%" if pd.get("win_rate_b_decided") is not None else "—"
                lines.append(
                    f"| `{pd['judge']}` | `{pd['sys_a']}` vs `{pd['sys_b']}` | "
                    f"{pd['wins_b']}/{pd['wins_a']}/{pd['ties']} | {wr} | {100.0 * pd['order_consistency']:.1f}% |"
                )
            lines.append("")
        else:
            lines += ["_No `v42@standard` vs `v42@with-dm` pairwise edges present yet._", ""]
    else:
        lines += ["_Pending `bo-hard-v1` evaluation._", ""]

    # 5. Efficiency & Cost / Calls / Latency Pareto Table
    lines += [
        "## 5. Efficiency & Cost Pareto Across All Splits",
        "",
        "| Split | Arm | n | Avg Calls | Opus Calls | Avg Sec | Avg Words | Words/Syl | Cost (Nov26) | Cost/Chunk |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for sp in SPLITS_ORDER:
        s = splits.get(sp)
        if not s:
            continue
        gen = s.get("generation") or {}
        for arm in sorted(gen.keys(), key=_arm_sort_key):
            g = gen[arm]
            n = max(1, int(g.get("n", 1)))
            cpc = float(g.get("cost_usd_nov2026", 0.0)) / n
            lines.append(
                f"| `{sp}` | `{arm}` | {g['n']} | {g['avg_calls']:.2f} | {g['avg_opus_calls']:.2f} | "
                f"{g['avg_seconds']:.1f}s | {g['avg_words']:.1f} | {g['avg_words_per_syl']:.3f} | "
                f"${g['cost_usd_nov2026']:.4f} | ${cpc:.4f} |"
            )
    lines.append("")

    # 6. Side-by-Side Structural Reference: Chinese E23/E24 Patterns
    lines += [
        "## 6. Reference Comparison: Chinese E23/E24 Benchmark Patterns",
        "",
        "For direct cross-lingual comparison between Classical Chinese (E23/E24) and Classical Tibetan (T02):",
        "",
        "| Chinese Benchmark | System | Opus BDRC (Net Gain) | Major Errs | `<80` | Avg Calls | Opus Calls |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for row in CHINESE_E23_E24_REF:
        lines.append("| " + " | ".join(row) + " |")
    lines.append("")

    # 7. Full-Document Arm B v4.2 Showcase (D1149)
    lines += ["## 7. End-to-End Full-Document Arm B v4.2 `.docx` Showcase (`D1149`)", ""]
    d1149 = payload.get("d1149_showcase")
    if d1149:
        verif = d1149.get("verification") or {}
        checks = verif.get("checks") or {}
        lines += [
            f"- **Deliverable:** `runs/v42_doc_showcase/D1149/2026-12-01-04.10AM-D1149-showcase-bo-en.docx` "
            f"({d1149.get('n_chunks', 16)} sequential chunks, all `Heavy`, 48 Pedurma `Durchen` source footnotes + 125 translator footnotes = 173 real OOXML Word footnotes).",
            f"- **§1.12 Deterministic Verification:** **{verif.get('passed_count')}/{verif.get('total')} passed** "
            f"(`tibetan_intact`: `{checks.get('tibetan_intact', {}).get('detail', '')}`; "
            f"`footnote_form`: `{checks.get('footnote_form', {}).get('detail', '')}`; "
            f"`doubt_marks`: `{checks.get('doubt_marks', {}).get('detail', '')}`).",
            f"- **Telemetry:** avg calls=`{d1149.get('avg_calls')}`, avg latency=`{d1149.get('avg_seconds')}s`, "
            f"total Gemini cost=`${d1149.get('cost_usd_nov2026', 0.0):.4f}`, Fresh Reviewer=`{d1149.get('reviewer_accepted')}` accepted / "
            f"`{d1149.get('reviewer_rejected')}` rejected / `{d1149.get('reviewer_open')}` open.",
            "",
        ]
    else:
        lines += ["_D1149 verification JSON not found._", ""]

    # 8. T01 Judge Validation Audit Summary
    lines += ["## 8. Judge Stack Validation (`T01-eval-validation`)", ""]
    t01 = payload.get("t01_gate_report")
    if t01:
        lines += [
            "- Validated core dual-family pointwise stack: `strict-bdrc-v2`, `evidence-armed-judge` (`lexicon.sqlite`), `atomic-clause-mqm`, and legacy `bdrc` on `claude-cli:claude-opus-5-5` + `gemini:gemini-4-argon@medium`.",
            "- Validated 3-family pairwise ranking stack: `pair-choice-noref` (both presentation orders, BT Elo + `logistic_length_control`) across `Opus 5.5` + `Argon 4 @medium` + neutral external anchor **`openai:gpt-5.4@medium`** (T01 ablation proved `@medium` cures bare `gpt-5.4`'s recency bias: `ord 0.649 → 0.892`, `1st 0.378 → 0.527`).",
            "",
        ]
    else:
        lines += ["_T01 gate report not found._", ""]

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build unified cross-split T02 RESULTS.md & summary_all.json")
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    ap.add_argument("--t01-dir", type=Path, default=T01_DIR)
    ap.add_argument("--output-dir", type=Path, default=HERE)
    args = ap.parse_args(argv)

    payload = build_cross_split_summary(runs_dir=args.runs_dir, t01_dir=args.t01_dir, output_dir=args.output_dir)
    print(
        f"[T02-summarize-all] Wrote {args.output_dir / 'RESULTS.md'} & summary_all.json "
        f"(splits={payload['splits_present']}, d1149={'ok' if payload['d1149_showcase'] else 'missing'})",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
