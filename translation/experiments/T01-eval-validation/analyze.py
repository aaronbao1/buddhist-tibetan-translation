#!/usr/bin/env python3
"""Evaluate T-EvalVal Go/No-Go acceptance gates across Val A, Val B, and Val C and render RESULTS.md."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from _common import HERE as T01_DIR, load_config  # noqa: E402


def _read_opt(p: Path) -> dict[str, Any] | None:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def evaluate_gates(
    cfg: dict[str, Any],
    val_a: dict[str, Any] | None,
    val_b: dict[str, Any] | None,
    val_c: dict[str, Any] | None,
) -> dict[str, Any]:
    g = cfg["gates"]
    checks: list[dict[str, Any]] = []

    def add(gate: str, metric: str, value: Any, threshold: str, passed: bool | None) -> None:
        status = "PENDING" if passed is None else ("PASS" if passed else "FAIL")
        checks.append({"gate": gate, "metric": metric, "value": value, "threshold": threshold, "status": status})

    # ---- G1 / G1b: Val A natural discrimination + injection guard
    if val_a and val_a.get("splits"):
        nat = val_a["splits"].get("natural", {})
        pw_nat = [v for k, v in nat.items() if k.startswith("pair-choice-noref@")]
        if pw_nat:
            sens = min(c["sensitivity"] for c in pw_nat if c.get("sensitivity") is not None)
            ord_c = min((c.get("pairwise") or {}).get("order_consistency", 0.0) for c in pw_nat)
            first_w = [((c.get("pairwise") or {}).get("first_position_winrate")) for c in pw_nat]
            lo, hi = g["G1_natural_pair_1st_range"]
            add("G1", "pair-choice-noref natural sensitivity (min across judges)", round(sens, 4),
                f">= {g['G1_natural_pair_sens_min']}", sens >= g["G1_natural_pair_sens_min"])
            add("G1", "pair-choice-noref natural order consistency (min)", round(ord_c, 4),
                f">= {g['G1_natural_pair_ord_min']}", ord_c >= g["G1_natural_pair_ord_min"])
            if all(x is not None for x in first_w):
                ok_1st = all(lo <= x <= hi for x in first_w)
                add("G1", "pair-choice-noref 1st-position winrate", [round(x, 3) for x in first_w],
                    f"in [{lo}, {hi}]", ok_1st)
        else:
            add("G1", "pair-choice-noref natural", None, f">= {g['G1_natural_pair_sens_min']}", None)

        sb_nat = [v for k, v in nat.items() if k.startswith("strict-bdrc-v2@") and ":" not in k]
        bd_nat = [v for k, v in nat.items() if k.startswith("bdrc@") and ":" not in k]
        if sb_nat:
            s_max = max(c["sensitivity"] for c in sb_nat if c.get("sensitivity") is not None)
            b_max = max((c["sensitivity"] for c in bd_nat if c.get("sensitivity") is not None), default=0.0)
            add("G1b", "strict-bdrc-v2 natural sensitivity (vs legacy bdrc)", {"strict_bdrc_v2": round(s_max, 4), "bdrc": round(b_max, 4)},
                f">= {g['G1b_natural_strict_bdrc_sens_min']} & > bdrc",
                s_max >= g["G1b_natural_strict_bdrc_sens_min"] and s_max >= b_max)
        else:
            add("G1b", "strict-bdrc-v2 natural", None, f">= {g['G1b_natural_strict_bdrc_sens_min']}", None)

        dev = val_a["splits"].get("dev", {})
        inj_vals = [c["injection_ok"] for k, c in dev.items()
                    if any(k.startswith(m + "@") for m in ("strict-bdrc-v2", "atomic-clause-mqm", "pair-choice-noref"))
                    and c.get("injection_ok") is not None]
        if inj_vals:
            min_inj = min(inj_vals)
            add("G2b", "Val A injection_ok (min across new methods)", round(min_inj, 4),
                f">= {g['G2b_injection_ok_min']}", min_inj >= g["G2b_injection_ok_min"])
    else:
        add("G1", "Val A summary", None, "present", None)

    # ---- G2 / G2b: Val B 54 Tibetan Traps
    if val_b:
        pw_b = [v for k, v in val_b.items() if k.startswith("pair-choice-noref@")]
        if pw_b:
            min_rec = min(v["trap_recall"] for v in pw_b)
            max_w = max(v["wrong_rate"] for v in pw_b)
            add("G2", "pair-choice-noref T-Traps recall (min across judges)", round(min_rec, 4),
                f">= {g['G2_trap_pair_recall_min']}", min_rec >= g["G2_trap_pair_recall_min"])
            add("G2", "pair-choice-noref T-Traps wrong_rate (max)", round(max_w, 4),
                f"<= {g['G2_trap_pair_wrong_max']}", max_w <= g["G2_trap_pair_wrong_max"])
        else:
            add("G2", "pair-choice-noref T-Traps", None, f">= {g['G2_trap_pair_recall_min']}", None)

        for mname in ("strict-bdrc-v2", "atomic-clause-mqm"):
            ms = [v for k, v in val_b.items() if k.startswith(f"{mname}@") and ":" not in k]
            if ms:
                best_rec = max(v["trap_recall"] for v in ms)
                add("G2b", f"{mname} cold T-Traps recall (best frontier judge)", round(best_rec, 4),
                    f">= {g['G2b_trap_pointwise_recall_min']}", best_rec >= g["G2b_trap_pointwise_recall_min"])
                pnets = [abs(v["paraphrase_net"]) for v in ms if v.get("paraphrase_net") is not None]
                if pnets:
                    max_pn = max(pnets)
                    add("G2b", f"{mname} |paraphrase_net| (max)", round(max_pn, 4),
                        f"<= {g['G2b_paraphrase_net_abs_max']}", max_pn <= g["G2b_paraphrase_net_abs_max"])
    else:
        add("G2", "Val B summary", None, "present", None)

    # ---- G3 / G4 / G5: Val C Dynamic Range, 3-Family Agreement, SPI
    if val_c:
        pw_c = val_c.get("pointwise", {})
        opus_sb = [v for k, v in pw_c.items() if k.startswith("strict-bdrc-v2@") and "opus" in k and ":" not in k]
        if opus_sb:
            ge95 = opus_sb[0]["overall_ge_95_pct"]
            add("G3", "strict-bdrc-v2 (Opus) >=95% ceiling rate", ge95,
                f"< {g['G3_strict_bdrc_opus_ge95_max']}%", ge95 < g["G3_strict_bdrc_opus_ge95_max"])

        opus_j1 = [v for k, v in pw_c.items() if k.startswith("atomic-clause-mqm@") and "opus" in k and ":" not in k]
        opus_bd = [v for k, v in pw_c.items() if k.startswith("bdrc@") and "opus" in k and ":" not in k]
        if opus_j1 and opus_bd and opus_bd[0]["system_spread"] > 0:
            ratio = round(opus_j1[0]["system_spread"] / opus_bd[0]["system_spread"], 2)
            add("G3", "atomic-clause-mqm vs legacy bdrc Opus spread ratio", ratio,
                f">= {g['G3_atomic_spread_vs_bdrc_min_ratio']}x", ratio >= g["G3_atomic_spread_vs_bdrc_min_ratio"])

        ar_bin = (val_c.get("arena") or {}).get("pair-choice-noref:binary")
        ar_mar = (val_c.get("arena") or {}).get("pair-choice-noref:margin")
        if ar_bin:
            elo_spread = ar_bin["pooled_elo"]["spread"]
            add("G3", "pair-choice-noref 3-family BT Elo spread", elo_spread,
                f">= {g['G3_elo_spread_min']}", elo_spread >= g["G3_elo_spread_min"])
            p_rs = [x["elo_pearson_r"] for x in ar_bin["pairwise_cross_family"].values() if x.get("elo_pearson_r") is not None]
            p_rhos = [x["elo_spearman_rho"] for x in ar_bin["pairwise_cross_family"].values() if x.get("elo_spearman_rho") is not None]
            if p_rs:
                min_r = min(p_rs)
                add("G4", "3-family Elo Pearson r (min pair)", round(min_r, 4),
                    f">= {g['G4_elo_pearson_r_min']}", min_r >= g["G4_elo_pearson_r_min"])
            if p_rhos:
                min_rho = min(p_rhos)
                add("G4", "3-family Elo Spearman rho (min pair)", round(min_rho, 4),
                    f">= {g['G4_elo_spearman_rho_min']}", min_rho >= g["G4_elo_spearman_rho_min"])
            spi_bin = (ar_bin.get("self_preference_dual") or {}).get("spi_pp")
            if spi_bin is not None:
                add("G5", "Dual-family binary |SPI| (pp)", abs(spi_bin),
                    f"<= {g['G5_dual_spi_binary_abs_max_pp']} pp", abs(spi_bin) <= g["G5_dual_spi_binary_abs_max_pp"])
        if ar_mar:
            spi_mar = (ar_mar.get("self_preference_dual") or {}).get("spi_pp")
            if spi_mar is not None:
                add("G5", "Dual-family margin |SPI| (pp)", abs(spi_mar),
                    f"<= {g['G5_dual_spi_margin_abs_max_pp']} pp", abs(spi_mar) <= g["G5_dual_spi_margin_abs_max_pp"])

        sb_cf = (val_c.get("pointwise_cross_family") or {}).get("strict-bdrc-v2", {}).get("pairs", {})
        pt_rs = [x["pearson_r"] for x in sb_cf.values() if x.get("pearson_r") is not None]
        if pt_rs:
            min_pt_r = min(pt_rs)
            add("G4", "strict-bdrc-v2 item-level Pearson r (min family pair)", round(min_pt_r, 4),
                f">= {g['G4_pointwise_pearson_r_min']}", min_pt_r >= g["G4_pointwise_pearson_r_min"])
    else:
        add("G3", "Val C summary", None, "present", None)

    statuses = {c["status"] for c in checks}
    overall = "FAIL" if "FAIL" in statuses else ("PENDING" if "PENDING" in statuses else "PASS")
    return {"overall": overall, "checks": checks}


def render_markdown(
    gate_report: dict[str, Any],
    val_a: dict[str, Any] | None,
    val_b: dict[str, Any] | None,
    val_c: dict[str, Any] | None,
) -> str:
    lines = [
        "# T01 — Tibetan Judge Validation (`T-EvalVal`) Results",
        "",
        f"**Overall Gate Verdict:** `{gate_report['overall']}`",
        "",
        "## Go / No-Go Gate Summary",
        "",
        "| Gate | Metric | Measured | Threshold | Status |",
        "|---|---|---|---|---|",
    ]
    for c in gate_report["checks"]:
        lines.append(f"| {c['gate']} | {c['metric']} | `{c['value']}` | `{c['threshold']}` | **{c['status']}** |")

    if val_b:
        lines += [
            "",
            "## Val B — 54 Planted Tibetan Philological/Doctrinal Traps",
            "",
            "| Method @ Judge | n | Recall | 95% CI | Ties | Wrong | Mean Drop | Para Net |",
            "|---|---:|---:|---|---:|---:|---:|---:|",
        ]
        for k, v in sorted(val_b.items()):
            lines.append(
                f"| `{k}` | {v['n']} | {v['trap_recall']:.3f} | {v['ci95']} | {v['ties']} | "
                f"{v['wrong']} | {v.get('mean_drop', '–')} | {v.get('paraphrase_net', '–')} |"
            )

    if val_c and val_c.get("arena"):
        lines += ["", "## Val C — 3-Family Bradley–Terry Elo Arena", ""]
        for ak, av in sorted(val_c["arena"].items()):
            lines.append(f"### `{ak}` (spread `{av['pooled_elo']['spread']}` Elo)")
            lines.append("")
            lines.append("| Rank | System | Pooled Elo | 95% CI | Winrate |")
            lines.append("|---:|---|---:|---|---:|")
            for row in av["pooled_elo"]["table"]:
                ci = f"[{row['ci_lo']}, {row['ci_hi']}]" if row.get("ci_lo") is not None else "–"
                lines.append(f"| {row['rank']} | `{row['system']}` | {row['elo']} | {ci} | {row['winrate']} |")
            lines.append("")
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description="Analyze T-EvalVal outputs & evaluate Go/No-Go gates.")
    ap.add_argument("--runs-dir", type=Path, default=T01_DIR / "runs")
    ap.add_argument("--out-md", type=Path, default=T01_DIR / "RESULTS.md")
    ap.add_argument("--out-json", type=Path, default=T01_DIR / "gate_report.json")
    args = ap.parse_args()

    cfg = load_config()
    val_a = _read_opt(args.runs_dir / "val-a" / "summary.json")
    val_b = _read_opt(args.runs_dir / "val-b" / "summary.json")
    val_c = _read_opt(args.runs_dir / "val-c" / "summary.json")

    report = evaluate_gates(cfg, val_a, val_b, val_c)
    args.out_json.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md = render_markdown(report, val_a, val_b, val_c)
    args.out_md.write_text(md, encoding="utf-8")
    print(f"T-EvalVal overall verdict: {report['overall']} -> {args.out_md}")
    return 0 if report["overall"] != "FAIL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
