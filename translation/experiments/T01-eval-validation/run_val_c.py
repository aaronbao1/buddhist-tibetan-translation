#!/usr/bin/env python3
"""Val C Runner & Summarizer: Real Tibetan System Discrimination, 3-Family Correlation & SPI.

Evaluates real Tibetan systems (`baseline@dm`, `baseline@flash`, `baseline@sonnet`, `baseline@opus`,
`baseline@argon`) on `bo-eval-val-v1` across 3 judge families (Claude Opus 5.5 + Gemini 4 Argon +
OpenAI GPT-5.4 as neutral external anchor), measuring pointwise dynamic range, 3-family correlation,
multi-family BT Elo, length-control beta0, dual SPI, and anchor-relative own-family bias.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import itertools
import json
import statistics
import sys
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from _common import (  # noqa: E402
    HERE as T01_DIR,
    REPO_BO,
    family_of_judge,
    load_bo_items,
    load_config,
    load_hyps,
    paired_boot_ci,
    pearson,
    resolve_lexicon_dir,
    slug,
)
from mitra_eval import methods  # noqa: E402
from mitra_eval.backends import complete as _complete  # noqa: E402
from mitra_eval.data import append_jsonl, read_jsonl  # noqa: E402
from mitra_eval.unsaturate import analyze_multi_family_arena  # noqa: E402


def load_val_c_systems(systems_dir: Path, arm_names: list[str], item_ids: set[str]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for arm in arm_names:
        p = systems_dir / f"{arm}.jsonl"
        if p.exists():
            hyps = {k: v for k, v in load_hyps(p).items() if k in item_ids}
            if hyps:
                out[arm] = hyps
    return out


def run_val_c_pointwise(
    items: list[dict[str, Any]],
    trans: dict[str, dict[str, str]],
    arms: list[str],
    method: str,
    spec: str,
    out_dir: Path,
    *,
    lexicon_dir: Path | None = None,
    jobs: int = 6,
    complete: Callable = _complete,
) -> Path:
    d = out_dir / "pointwise"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{method}@{slug(spec)}.jsonl"
    m = methods.get(method)
    pv = methods.version(method)
    done = {(r["arm"], r["id"]) for r in (read_jsonl(out) if out.exists() else []) if r.get("pv", pv) == pv}

    tasks = [
        (arm, it, trans[arm][it["id"]])
        for arm in arms if arm in trans
        for it in items if it["id"] in trans[arm] and (arm, it["id"]) not in done
    ]
    if not tasks:
        return out

    lock = threading.Lock()
    ok = bad = 0

    def one(t):
        arm, it, hyp = t
        t0 = time.time()
        kw: dict[str, Any] = {"complete": complete}
        if method == "evidence-armed-judge" and lexicon_dir is not None:
            kw["resources_dir"] = lexicon_dir
        clean_it = {k: v for k, v in it.items() if k != "ref"}
        v = m.fn(clean_it, hyp, spec, **kw)
        return {
            "arm": arm,
            "id": it["id"],
            "group": it["group"],
            "method": method,
            "judge": spec,
            "pv": pv,
            **{k: v[k] for k in m.signals if k in v},
            "weighted_errors": v.get("weighted_errors"),
            "n_clauses": v.get("n_clauses"),
            "calque_tax": v.get("calque_tax"),
            "script_hygiene": v.get("script_hygiene"),
            "n_errors": len(v.get("errors") or []),
            "dims": v.get("dims"),
            "secs": round(time.time() - t0, 2),
        }

    with cf.ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        futs = {ex.submit(one, t): t for t in tasks}
        for f in cf.as_completed(futs):
            try:
                row = f.result()
                with lock:
                    append_jsonl(out, row)
                    ok += 1
            except Exception as e:
                with lock:
                    bad += 1
                print(f"  FAILED {futs[f][0]}:{futs[f][1]['id']}: {str(e)[:250]}", file=sys.stderr, flush=True)
    return out


def run_val_c_arena(
    items: list[dict[str, Any]],
    trans: dict[str, dict[str, str]],
    arms: list[str],
    method: str,
    spec: str,
    out_dir: Path,
    *,
    jobs: int = 6,
    complete: Callable = _complete,
) -> Path:
    d = out_dir / "arena"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{method}@{slug(spec)}.jsonl"
    m = methods.get(method)
    pv = methods.version(method)
    done = {
        (r["item"], r["sys_a"], r["sys_b"], r["first"])
        for r in (read_jsonl(out) if out.exists() else [])
        if r.get("pv", pv) == pv
    }

    present_arms = [a for a in arms if a in trans]
    pairs = list(itertools.combinations(present_arms, 2))
    tasks = [
        (it, sa, sb, first)
        for sa, sb in pairs
        for it in items
        if it["id"] in trans[sa] and it["id"] in trans[sb]
        for first in ("a", "b")
        if (it["id"], sa, sb, first) not in done
    ]
    if not tasks:
        return out

    lock = threading.Lock()
    ok = bad = 0

    def one(t):
        it, sa, sb, first = t
        ha, hb = trans[sa][it["id"]], trans[sb][it["id"]]
        h1, h2 = (ha, hb) if first == "a" else (hb, ha)
        t0 = time.time()
        clean_it = {k: v for k, v in it.items() if k != "ref"}
        v = m.fn(clean_it, h1, h2, spec, complete=complete)
        score_a, score_b = (v["score_1"], v["score_2"]) if first == "a" else (v["score_2"], v["score_1"])
        return {
            "item": it["id"],
            "group": it["group"],
            "sys_a": sa,
            "sys_b": sb,
            "first": first,
            "score_a": score_a,
            "score_b": score_b,
            "margin": v.get("margin"),
            "len_a": len(ha.split()),
            "len_b": len(hb.split()),
            "method": method,
            "judge": spec,
            "pv": pv,
            "secs": round(time.time() - t0, 2),
        }

    with cf.ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        futs = {ex.submit(one, t): t for t in tasks}
        for f in cf.as_completed(futs):
            try:
                row = f.result()
                with lock:
                    append_jsonl(out, row)
                    ok += 1
            except Exception as e:
                with lock:
                    bad += 1
                print(f"  FAILED {futs[f][1]}v{futs[f][2]}:{futs[f][0]['id']}: {str(e)[:250]}", file=sys.stderr, flush=True)
    return out


def _pointwise_summary(
    score_maps: dict[str, dict[str, float]],
    arms: list[str],
    groups: dict[str, str],
    contrasts: list[tuple[str, str]],
) -> dict[str, Any]:
    per_arm = {}
    all_vals: list[float] = []
    arm_means: list[float] = []
    for arm in arms:
        vals = list(score_maps.get(arm, {}).values())
        if not vals:
            continue
        all_vals.extend(vals)
        mu = statistics.fmean(vals)
        arm_means.append(mu)
        qs = statistics.quantiles(vals, n=4) if len(vals) >= 4 else [min(vals), statistics.median(vals), max(vals)]
        per_arm[arm] = {
            "n": len(vals),
            "mean": round(mu, 2),
            "sd": round(statistics.pstdev(vals), 2),
            "median": round(statistics.median(vals), 2),
            "iqr": round(qs[2] - qs[0], 2),
            "min": round(min(vals), 2),
            "max": round(max(vals), 2),
            "ge_95_pct": round(100.0 * sum(1 for x in vals if x >= 95.0) / len(vals), 1),
        }
    contrast_out = {
        f"{b}_minus_{a}": paired_boot_ci(score_maps.get(a, {}), score_maps.get(b, {}), groups)
        for a, b in contrasts
        if score_maps.get(a) and score_maps.get(b)
    }
    qs_all = statistics.quantiles(all_vals, n=4) if len(all_vals) >= 4 else [0.0, 0.0, 0.0]
    return {
        "per_arm": per_arm,
        "contrasts": contrast_out,
        "system_spread": round(max(arm_means) - min(arm_means), 2) if len(arm_means) >= 2 else 0.0,
        "overall_sd": round(statistics.pstdev(all_vals), 2) if len(all_vals) >= 2 else 0.0,
        "overall_iqr": round(qs_all[2] - qs_all[0], 2) if len(all_vals) >= 4 else 0.0,
        "overall_ge_95_pct": round(100.0 * sum(1 for x in all_vals if x >= 95.0) / len(all_vals), 1) if all_vals else 0.0,
    }


def summarize_val_c(
    items: list[dict[str, Any]],
    arms: list[str],
    system_families: dict[str, str],
    out_dir: Path,
    *,
    anchor_family: str = "openai",
    boots: int = 300,
) -> dict[str, Any]:
    groups = {it["id"]: it["group"] for it in items}
    contrasts = [
        ("baseline@dm", "baseline@opus"),
        ("baseline@dm", "baseline@argon"),
        ("baseline@flash", "baseline@opus"),
        ("baseline@flash", "baseline@argon"),
        ("baseline@sonnet", "baseline@opus"),
        ("baseline@argon", "baseline@opus"),
    ]
    out: dict[str, Any] = {"pointwise": {}, "pointwise_cross_family": {}, "arena": {}}

    pw_dir = out_dir / "pointwise"
    loaded_maps: dict[str, dict[str, dict[str, float]]] = {}
    if pw_dir.exists():
        for p in sorted(pw_dir.glob("*.jsonl")):
            mname = p.stem.split("@")[0]
            try:
                m = methods.get(mname)
                pv = methods.version(mname)
            except KeyError:
                continue
            rows = [r for r in read_jsonl(p) if r.get("pv", pv) == pv]
            for sig in m.signals:
                smap: dict[str, dict[str, float]] = defaultdict(dict)
                for r in rows:
                    if r.get(sig) is not None:
                        smap[r["arm"]][r["id"]] = float(r[sig])
                if not smap:
                    continue
                key = p.stem if sig == "score" else f"{p.stem}:{sig}"
                loaded_maps[key] = smap
                out["pointwise"][key] = _pointwise_summary(smap, arms, groups, contrasts)

    # Full pairwise cross-family pointwise correlations & Claude-vs-Gemini pointwise SPI
    by_msig: dict[str, dict[str, str]] = defaultdict(dict)
    for key in loaded_maps:
        base, _, sig = key.partition(":")
        mname, _, jslug = base.partition("@")
        msig = f"{mname}:{sig}" if sig else mname
        fam = family_of_judge(jslug)
        # Prefer frontier judge (argon over flash) when multiple Gemini judges exist
        if fam not in by_msig[msig] or "argon" in jslug:
            by_msig[msig][fam] = key

    for msig, fkeys in sorted(by_msig.items()):
        fams = sorted(fkeys)
        if len(fams) < 2:
            continue
        pair_corrs = {}
        for i in range(len(fams)):
            for j in range(i + 1, len(fams)):
                f1, f2 = fams[i], fams[j]
                m1, m2 = loaded_maps[fkeys[f1]], loaded_maps[fkeys[f2]]
                xs, ys = [], []
                for arm in arms:
                    for iid in sorted(set(m1.get(arm, {})) & set(m2.get(arm, {}))):
                        xs.append(m1[arm][iid])
                        ys.append(m2[arm][iid])
                pair_corrs[f"{f1}__vs__{f2}"] = {"n_shared": len(xs), "pearson_r": pearson(xs, ys)}

        spi_pt = None
        if "claude" in fkeys and "gemini" in fkeys:
            mc, mg = loaded_maps[fkeys["claude"]], loaded_maps[fkeys["gemini"]]
            c_arms = [a for a in arms if system_families.get(a) == "claude"]
            g_arms = [a for a in arms if system_families.get(a) == "gemini"]
            v_cc = [v for a in c_arms for v in mc.get(a, {}).values()]
            v_cg = [v for a in g_arms for v in mc.get(a, {}).values()]
            v_gc = [v for a in c_arms for v in mg.get(a, {}).values()]
            v_gg = [v for a in g_arms for v in mg.get(a, {}).values()]
            if v_cc and v_cg and v_gc and v_gg:
                spi_pt = round(
                    (statistics.fmean(v_cc) - statistics.fmean(v_cg))
                    - (statistics.fmean(v_gc) - statistics.fmean(v_gg)),
                    2,
                )
        out["pointwise_cross_family"][msig] = {"pairs": pair_corrs, "pointwise_spi_pts": spi_pt}

    # Multi-family BT Elo arena (Claude + Gemini + OpenAI external anchor)
    ar_dir = out_dir / "arena"
    if ar_dir.exists():
        by_method: dict[str, dict[str, list[dict]]] = defaultdict(dict)
        for p in sorted(ar_dir.glob("*.jsonl")):
            mname = p.stem.split("@")[0]
            try:
                pv = methods.version(mname)
            except KeyError:
                continue
            rows = [r for r in read_jsonl(p) if r.get("pv", pv) == pv]
            if not rows:
                continue
            jslug = p.stem.split("@", 1)[1]
            fam = family_of_judge(jslug)
            if fam not in by_method[mname] or "argon" in jslug:
                by_method[mname][fam] = rows

        for mname, fam_rows in sorted(by_method.items()):
            if len(fam_rows) >= 2:
                present_arms = sorted({r["sys_a"] for rs in fam_rows.values() for r in rs}
                                      | {r["sys_b"] for rs in fam_rows.values() for r in rs})
                out["arena"][f"{mname}:binary"] = analyze_multi_family_arena(
                    fam_rows, present_arms, system_families=system_families,
                    anchor_family=anchor_family, groups=groups, boots=boots, use_margin=False,
                )
                out["arena"][f"{mname}:margin"] = analyze_multi_family_arena(
                    fam_rows, present_arms, system_families=system_families,
                    anchor_family=anchor_family, groups=groups, boots=boots, use_margin=True,
                )

    (out_dir / "summary.json").parent.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def main() -> int:
    cfg = load_config()
    ap = argparse.ArgumentParser(description="Run & summarize T-EvalVal Val C (3-family real systems).")
    ap.add_argument("--items", type=Path, default=REPO_BO / cfg["data_paths"]["eval_val_items"])
    ap.add_argument("--systems-dir", type=Path, default=T01_DIR / "runs" / "val-c" / "systems")
    ap.add_argument("--out-dir", type=Path, default=T01_DIR / "runs" / "val-c")
    ap.add_argument("--lexicon-dir", type=Path, default=None)
    ap.add_argument("--point-methods", nargs="*",
                    default=cfg["methods"]["pointwise_cold"] + cfg["methods"]["pointwise_armed"])
    ap.add_argument("--arena-methods", nargs="*", default=cfg["methods"]["pairwise"])
    ap.add_argument("--judges", nargs="*",
                    default=[cfg["judges"]["claude"], cfg["judges"]["gemini"], cfg["judges"]["openai"]])
    ap.add_argument("--split", choices=["dev", "all"], default="dev")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--summarize-only", action="store_true")
    args = ap.parse_args()

    items = load_bo_items(args.items)
    if args.split == "dev":
        items = [it for it in items if it["split"] == "dev"]
    arms = list(cfg["val_c_systems"])
    trans = load_val_c_systems(args.systems_dir, arms, {it["id"] for it in items})
    lex_dir = resolve_lexicon_dir(cfg, args.lexicon_dir)

    if not args.summarize_only:
        for spec in args.judges:
            for pm in args.point_methods:
                run_val_c_pointwise(items, trans, arms, pm, spec, args.out_dir, lexicon_dir=lex_dir, jobs=args.jobs)
            for am in args.arena_methods:
                run_val_c_arena(items, trans, arms, am, spec, args.out_dir, jobs=args.jobs)

    res = summarize_val_c(items, arms, cfg["val_c_systems"], args.out_dir, anchor_family=cfg["anchor_family"])
    print("\n=== T-EvalVal Val C SUMMARY ===")
    for k, v in res["pointwise"].items():
        print(f"  {k:52s} spread={v['system_spread']:5.2f} sd={v['overall_sd']:5.2f} >=95:{v['overall_ge_95_pct']:4.1f}%")
    for ak, av in res["arena"].items():
        tbl = " > ".join(f"{r['system']}({r['elo']:.0f})" for r in av["pooled_elo"]["table"])
        spi = (av.get("self_preference_dual") or {}).get("spi_pp")
        print(f"  ARENA {ak:28s} spread={av['pooled_elo']['spread']:5.1f} Elo | dual_SPI={spi}pp | {tbl}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
