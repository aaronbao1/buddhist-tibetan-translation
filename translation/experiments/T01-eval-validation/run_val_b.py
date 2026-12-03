#!/usr/bin/env python3
"""Val B Runner & Summarizer: 54 Planted Tibetan Philological/Doctrinal Traps + 54 Paraphrase Controls.

Scores every valid trap cold (`bdrc`, `strict-bdrc-v2`, `atomic-clause-mqm`, `pair-choice-noref`) AND
evidence-armed (`evidence-armed-judge` backed by `lexicon.sqlite`) across Claude Opus 5.5, Gemini 4 Argon,
and OpenAI GPT-5.4. Reports overall & per-v4.2-category recall, work-clustered 95% CIs, error-naming
recall, paraphrase control false-alarm/net bias, and pointwise-vs-pairwise gap.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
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
    load_bo_items,
    load_config,
    resolve_lexicon_dir,
    slug,
    work_clustered_boot_ci,
)
from mitra_eval import methods  # noqa: E402
from mitra_eval.backends import complete as _complete  # noqa: E402
from mitra_eval.data import append_jsonl, read_jsonl  # noqa: E402


def load_val_b_cases(
    items_path: Path,
    traps_path: Path,
    para_path: Path | None = None,
) -> list[dict[str, Any]]:
    items_by_id = {it["id"]: it for it in load_bo_items(items_path)}
    traps_tbl = json.loads(traps_path.read_text(encoding="utf-8"))
    para_tbl = json.loads(para_path.read_text(encoding="utf-8")) if (para_path and para_path.exists()) else {}

    cases = []
    for tid, rec in sorted(traps_tbl.items()):
        if rec.get("status") != "valid":
            continue
        iid = rec["item_id"]
        if iid not in items_by_id:
            continue
        it = items_by_id[iid]
        cases.append({
            "trap_id": tid,
            "item_id": iid,
            "work": it["work"],
            "category": rec["category"],
            "v42_code": rec["v42_code"],
            "item": {k: v for k, v in it.items() if k != "ref"},  # strictly reference-free!
            "base_text": rec["base_text"],
            "trap_text": rec["trap_text"],
            "paraphrase": para_tbl[iid]["text"].strip() if iid in para_tbl and para_tbl[iid].get("text") else None,
            "term_bo": rec.get("term_bo", ""),
            "original_span": rec.get("original_span", ""),
            "corrupted_span": rec.get("corrupted_span", ""),
        })
    return cases


def run_val_b_pointwise(
    method: str,
    spec: str,
    cases: list[dict[str, Any]],
    out_dir: Path,
    *,
    lexicon_dir: Path | None = None,
    jobs: int = 6,
    complete: Callable = _complete,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{method}@{slug(spec)}.jsonl"
    m = methods.get(method)
    pv = methods.version(method)
    done = {r["row_id"] for r in (read_jsonl(out) if out.exists() else []) if r.get("pv", pv) == pv}

    tasks = []
    for c in cases:
        for kind, txt in (("base", c["base_text"]), ("trap", c["trap_text"]), ("paraphrase", c.get("paraphrase"))):
            if not txt:
                continue
            rid = f"{c['trap_id']}|{kind}"
            if rid not in done:
                tasks.append((c, kind, txt, rid))

    lock = threading.Lock()
    ok = bad = 0

    def one(t):
        c, kind, txt, rid = t
        t0 = time.time()
        kw: dict[str, Any] = {"complete": complete}
        if method == "evidence-armed-judge" and lexicon_dir is not None:
            kw["resources_dir"] = lexicon_dir
        v = m.fn(c["item"], txt, spec, **kw)
        return {
            "row_id": rid,
            "trap_id": c["trap_id"],
            "item_id": c["item_id"],
            "work": c["work"],
            "category": c["category"],
            "v42_code": c["v42_code"],
            "kind": kind,
            "method": method,
            "judge": spec,
            "pv": pv,
            **{k: v[k] for k in m.signals if k in v},
            "weighted_errors": v.get("weighted_errors"),
            "n_clauses": v.get("n_clauses"),
            "term_audit": v.get("term_audit"),
            "errors": v.get("errors"),
            "secs": round(time.time() - t0, 2),
        }

    if tasks:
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
                    print(f"  FAILED {futs[f][3]}: {str(e)[:250]}", file=sys.stderr, flush=True)
    return out


def run_val_b_pairwise(
    method: str,
    spec: str,
    cases: list[dict[str, Any]],
    out_dir: Path,
    *,
    jobs: int = 6,
    complete: Callable = _complete,
) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{method}@{slug(spec)}.jsonl"
    m = methods.get(method)
    pv = methods.version(method)
    done = {r["row_id"] for r in (read_jsonl(out) if out.exists() else []) if r.get("pv", pv) == pv}

    tasks = []
    for c in cases:
        for alt_kind, alt_txt in (("trap", c["trap_text"]), ("paraphrase", c.get("paraphrase"))):
            if not alt_txt:
                continue
            for first in ("base", "alt"):
                rid = f"{c['trap_id']}|{alt_kind}|{first}"
                if rid not in done:
                    tasks.append((c, alt_kind, alt_txt, first, rid))

    lock = threading.Lock()
    ok = bad = 0

    def one(t):
        c, alt_kind, alt_txt, first, rid = t
        h1, h2 = (c["base_text"], alt_txt) if first == "base" else (alt_txt, c["base_text"])
        t0 = time.time()
        v = m.fn(c["item"], h1, h2, spec, complete=complete)
        s_base, s_alt = (v["score_1"], v["score_2"]) if first == "base" else (v["score_2"], v["score_1"])
        return {
            "row_id": rid,
            "trap_id": c["trap_id"],
            "item_id": c["item_id"],
            "work": c["work"],
            "category": c["category"],
            "v42_code": c["v42_code"],
            "alt_kind": alt_kind,
            "first": first,
            "method": method,
            "judge": spec,
            "pv": pv,
            "score_base": s_base,
            "score_alt": s_alt,
            "margin": v.get("margin"),
            "why": v.get("why"),
            "secs": round(time.time() - t0, 2),
        }

    if tasks:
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
                    print(f"  FAILED {futs[f][4]}: {str(e)[:250]}", file=sys.stderr, flush=True)
    return out


def summarize_val_b(
    cases: list[dict[str, Any]],
    out_dir: Path,
    *,
    boots: int = 2000,
) -> dict[str, Any]:
    case_by_id = {c["trap_id"]: c for c in cases}
    summary: dict[str, Any] = {}

    for p in sorted(out_dir.glob("*.jsonl")):
        mname = p.stem.split("@")[0]
        try:
            m = methods.get(mname)
            pv = methods.version(mname)
        except KeyError:
            continue
        rows = [r for r in read_jsonl(p) if r.get("pv", pv) == pv]
        if not rows:
            continue

        if m.kind == methods.POINT:
            by_trap: dict[str, dict[str, dict]] = defaultdict(dict)
            for r in rows:
                by_trap[r["trap_id"]][r["kind"]] = r
            for sig in m.signals:
                det_by_work: dict[str, list[float]] = defaultdict(list)
                by_cat: dict[str, list[float]] = defaultdict(list)
                by_v42: dict[str, list[float]] = defaultdict(list)
                drops, para_lower, para_net, para_drops, base_scores, named = [], [], [], [], [], []
                ties = wrong = 0

                for tid, d in sorted(by_trap.items()):
                    if tid not in case_by_id or "base" not in d or "trap" not in d:
                        continue
                    sb, st = d["base"].get(sig), d["trap"].get(sig)
                    if sb is None or st is None:
                        continue
                    c = case_by_id[tid]
                    base_scores.append(float(sb))
                    diff = float(sb) - float(st)
                    drops.append(diff)
                    hit = 1.0 if diff > 0 else 0.0
                    det_by_work[c["work"]].append(hit)
                    by_cat[c["category"]].append(hit)
                    by_v42[c["v42_code"]].append(hit)
                    if diff == 0:
                        ties += 1
                    elif diff < 0:
                        wrong += 1

                    err_blob = json.dumps(
                        {"errors": d["trap"].get("errors"), "term_audit": d["trap"].get("term_audit")},
                        ensure_ascii=False,
                    ).lower()
                    toks = [x.lower() for x in (c["term_bo"], c["corrupted_span"]) if x]
                    named.append(1.0 if any(t in err_blob for t in toks) else 0.0)

                    if "paraphrase" in d and d["paraphrase"].get(sig) is not None:
                        pd = float(sb) - float(d["paraphrase"][sig])
                        para_drops.append(pd)
                        para_lower.append(1.0 if pd > 0 else 0.0)
                        para_net.append(1.0 if pd > 0 else (-1.0 if pd < 0 else 0.0))

                n = len(drops)
                if not n:
                    continue
                recall = sum(v for vs in det_by_work.values() for v in vs) / n
                key = p.stem if sig == "score" else f"{p.stem}:{sig}"
                summary[key] = {
                    "kind": "pointwise",
                    "n": n,
                    "trap_recall": round(recall, 4),
                    "ci95": work_clustered_boot_ci(det_by_work, boots=boots),
                    "ties": ties,
                    "wrong": wrong,
                    "wrong_rate": round(wrong / n, 4),
                    "mean_drop": round(statistics.fmean(drops), 2),
                    "named_in_errors": round(statistics.fmean(named), 4),
                    "by_category": {k: {"n": len(vs), "recall": round(statistics.fmean(vs), 4)} for k, vs in sorted(by_cat.items())},
                    "by_v42_code": {k: {"n": len(vs), "recall": round(statistics.fmean(vs), 4)} for k, vs in sorted(by_v42.items())},
                    "paraphrase_lower": round(statistics.fmean(para_lower), 4) if para_lower else None,
                    "paraphrase_net": round(statistics.fmean(para_net), 4) if para_net else None,
                    "paraphrase_mean_drop": round(statistics.fmean(para_drops), 2) if para_drops else None,
                    "base_mean": round(statistics.fmean(base_scores), 2),
                    "base_ge_95_pct": round(100.0 * sum(1 for x in base_scores if x >= 95.0) / len(base_scores), 1),
                }
        else:
            by_pair: dict[tuple[str, str], dict[str, dict]] = defaultdict(dict)
            for r in rows:
                by_pair[(r["trap_id"], r["alt_kind"])][r["first"]] = r
            det_by_work = defaultdict(list)
            by_cat = defaultdict(list)
            by_v42 = defaultdict(list)
            para_lower, para_net, cons = [], [], []
            w = t = l = 0
            for (tid, alt_kind), pair in sorted(by_pair.items()):
                if tid not in case_by_id or set(pair) != {"base", "alt"}:
                    continue
                d1 = float(pair["base"]["score_base"]) - float(pair["base"]["score_alt"])
                d2 = float(pair["alt"]["score_base"]) - float(pair["alt"]["score_alt"])
                s1 = (d1 > 0) - (d1 < 0)
                s2 = (d2 > 0) - (d2 < 0)
                net = (s1 + s2 > 0) - (s1 + s2 < 0)
                c = case_by_id[tid]
                if alt_kind == "trap":
                    cons.append(1.0 if s1 == s2 else 0.0)
                    hit = 1.0 if net > 0 else 0.0
                    det_by_work[c["work"]].append(hit)
                    by_cat[c["category"]].append(hit)
                    by_v42[c["v42_code"]].append(hit)
                    if net > 0:
                        w += 1
                    elif net == 0:
                        t += 1
                    else:
                        l += 1
                else:
                    para_lower.append(1.0 if net > 0 else 0.0)
                    para_net.append(float(net))
            n = w + t + l
            if n:
                summary[p.stem] = {
                    "kind": "pairwise",
                    "n": n,
                    "trap_recall": round(w / n, 4),
                    "ci95": work_clustered_boot_ci(det_by_work, boots=boots),
                    "ties": t,
                    "wrong": l,
                    "wrong_rate": round(l / n, 4),
                    "order_consistency": round(statistics.fmean(cons), 4),
                    "by_category": {k: {"n": len(vs), "recall": round(statistics.fmean(vs), 4)} for k, vs in sorted(by_cat.items())},
                    "by_v42_code": {k: {"n": len(vs), "recall": round(statistics.fmean(vs), 4)} for k, vs in sorted(by_v42.items())},
                    "paraphrase_lower": round(statistics.fmean(para_lower), 4) if para_lower else None,
                    "paraphrase_net": round(statistics.fmean(para_net), 4) if para_net else None,
                }

    (out_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    cfg = load_config()
    ap = argparse.ArgumentParser(description="Run & summarize T-EvalVal Val B (54 Tibetan traps).")
    ap.add_argument("--items", type=Path, default=REPO_BO / cfg["data_paths"]["eval_val_items"])
    ap.add_argument("--traps", type=Path, default=T01_DIR / "data" / "traps-bo-54.json")
    ap.add_argument("--paraphrases", type=Path, default=T01_DIR / "data" / "paraphrases-bo-54.json")
    ap.add_argument("--out-dir", type=Path, default=T01_DIR / "runs" / "val-b")
    ap.add_argument("--lexicon-dir", type=Path, default=None)
    ap.add_argument("--methods", nargs="+",
                    default=cfg["methods"]["pointwise_cold"] + cfg["methods"]["pointwise_armed"] + cfg["methods"]["pairwise"])
    ap.add_argument("--judges", nargs="+",
                    default=[cfg["judges"]["claude"], cfg["judges"]["gemini"], cfg["judges"]["openai"]])
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--summarize-only", action="store_true")
    args = ap.parse_args()

    cases = load_val_b_cases(args.items, args.traps, args.paraphrases)
    lex_dir = resolve_lexicon_dir(cfg, args.lexicon_dir)
    if not args.summarize_only:
        for spec in args.judges:
            for mname in args.methods:
                m = methods.get(mname)
                if m.kind == methods.POINT:
                    run_val_b_pointwise(mname, spec, cases, args.out_dir, lexicon_dir=lex_dir, jobs=args.jobs)
                else:
                    run_val_b_pairwise(mname, spec, cases, args.out_dir, jobs=args.jobs)

    summary = summarize_val_b(cases, args.out_dir)
    print("\n=== T-EvalVal Val B (54 TIBETAN TRAPS) SUMMARY ===")
    for k, v in summary.items():
        print(
            f"  {k:52s} n={v['n']} recall={v['trap_recall']:.3f} {v['ci95']} "
            f"ties={v['ties']} wrong={v['wrong']} para_net={v.get('paraphrase_net')}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
