"""Runner and aggregation for the BDRC judge.

Rows go to judges/<judge-slug>/bdrc.jsonl (append-only, resumable). A failed judgment leaves no row.

Aggregation:
  v1    pooled mean of score_overall over every judge row for a system (his v1 model_scores; no CIs).
  v1.1  average the judges per passage, then average over passages. The 95 % interval is a percentile
        bootstrap over passages (1,000 resamples). His v1.1 statistics code is not public, so the interval
        is our reimplementation of the dashboard's description, not his code.
"""

from __future__ import annotations

import random
import statistics
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from bdrc_eval import judge, prompts
from mitra_eval.data import append_jsonl, read_jsonl

FILE = "bdrc.jsonl"


def plan(items: dict, systems: dict, ids: list[str]) -> list[tuple[str, str]]:
    return [(iid, s) for s in sorted(systems) for iid in ids if systems[s].get(iid)]


def run(items: dict, systems: dict, ids: list[str], spec: str, out: Path, *, blind: bool = False,
        parse_mode: str = "extract_single_object", jobs: int = 4, complete=None) -> tuple[int, int]:
    have = {(r["item"], r["system"], r.get("blind", False)) for r in read_jsonl(out)} if out.exists() else set()
    tasks = [t for t in plan(items, systems, ids) if (*t, blind) not in have]
    print(f"bdrc: {len(tasks)} calls to {spec} ({len(have)} already done)", file=sys.stderr)
    kw = {"complete": complete} if complete else {}

    def one(t):
        iid, s = t
        v = judge.judge_one(items[iid], s, systems[s][iid], spec, blind=blind, parse_mode=parse_mode, **kw)
        return {"item": iid, "lang": items[iid]["lang"], "system": s, "judge": spec, "blind": blind,
                "prompt_template_id": prompts.PROMPT_TEMPLATE_ID, **v}

    ok = bad = 0
    with ThreadPoolExecutor(max_workers=jobs) as ex:
        futs = {ex.submit(one, t): t for t in tasks}
        for f in as_completed(futs):
            try:
                append_jsonl(out, f.result())
                ok += 1
            except Exception as e:  # noqa: BLE001  (one bad candidate must not kill the run)
                bad += 1
                print(f"  failed {futs[f]}: {e}", file=sys.stderr)
    return ok, bad


def _mean(xs) -> float | None:
    xs = list(xs)
    return round(statistics.fmean(xs), 2) if xs else None


def report(rows: list[dict], *, method: str = "v1.1", boots: int = 1000, seed: int = 20261110) -> list[dict]:
    """Per-system table, best first. `rows` may mix judges; pass one judge's rows for a single-judge table."""
    if method not in ("v1", "v1.1"):
        raise ValueError(f"unknown method {method!r}")
    by_sys: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_sys[r["system"]].append(r)
    rng = random.Random(seed)
    out = []
    for s, rs in by_sys.items():
        per_item = defaultdict(list)
        for r in rs:
            per_item[r["item"]].append(r["score_overall"])
        passage = [statistics.fmean(v) for _, v in sorted(per_item.items())]
        row = {"system": s, "n_items": len(per_item), "n_rows": len(rs), "judges": sorted({r["judge"] for r in rs}),
               "score": _mean(r["score_overall"] for r in rs) if method == "v1" else _mean(passage),
               "ci_lo": None, "ci_hi": None}
        if method == "v1.1" and boots and passage:
            bs = sorted(statistics.fmean(rng.choice(passage) for _ in passage) for _ in range(boots))
            row["ci_lo"], row["ci_hi"] = round(bs[int(0.025 * boots)], 2), round(bs[int(0.975 * boots) - 1], 2)
        for k in judge.SCORES[1:]:
            row[k] = _mean(r[k] for r in rs)
        for k in judge.FLAGS:
            row[f"{k}_rate"] = round(sum(r[k] for r in rs) / len(rs), 4)
        row["mqm_errors_per_row"] = round(sum(len(r["mqm_errors"]) for r in rs) / len(rs), 2)
        out.append(row)
    out.sort(key=lambda r: (-(r["score"] or 0), r["system"]))
    for i, r in enumerate(out, 1):
        r["rank"] = i
    return out


def markdown(table: list[dict], title: str) -> str:
    out = [f"# {title}", "",
           "| # | system | overall | 95% CI | adequacy | terminology | doctrine | style | critical | omission | "
           "addition | errors/row | items |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in table:
        ci = f"{r['ci_lo']:.1f}–{r['ci_hi']:.1f}" if r["ci_lo"] is not None else "–"
        out.append(f"| {r['rank']} | {r['system']} | {r['score']} | {ci} | {r['semantic_adequacy_score']} | "
                   f"{r['terminology_score']} | {r['doctrinal_precision_score']} | {r['style_register_score']} | "
                   f"{r['critical_failure_rate']} | {r['omission_flag_rate']} | {r['addition_flag_rate']} | "
                   f"{r['mqm_errors_per_row']} | {r['n_items']} |")
    return "\n".join(out) + "\n"
