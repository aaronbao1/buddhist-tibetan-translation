#!/usr/bin/env python3
"""Resumable, atomic-write benchmark generation runner for T02 (Arms A, B, and C).

Runs any subset of Arm A baselines, Arm B (Tibetan v4.2 workflow), and Arm C (Chinese-Direct port)
on `mitra-bo-wd`, `bo-gen-v1`, `bo-gen-v1-core64`, or `bo-hard-v1`, writing resumable JSONL outputs to
`runs/<split>/<arm>.jsonl`.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PIPELINE_SRC = REPO / "pipeline" / "src"
if str(PIPELINE_SRC) not in sys.path:
    sys.path.insert(0, str(PIPELINE_SRC))

from tibetan_workflow.clients import dharmamitra_bo as DM  # noqa: E402
from tibetan_workflow.llm import backends as B  # noqa: E402
from tibetan_workflow.translate import baselines as ARM_A  # noqa: E402
from tibetan_workflow.translate import chinese_direct as ARM_C  # noqa: E402
from tibetan_workflow.translate import v42_pipeline as ARM_B  # noqa: E402

CONFIG_PATH = HERE / "config.json"
RUNS_DIR = HERE / "runs"

ALL_ARMS = [
    # Arm A
    "baseline@dm",
    "0shot@flash",
    "src10@flash",
    "0shot@argon",
    "src10@argon",
    "src10@argon-high",
    "0shot@sonnet",
    "src10@sonnet",
    "0shot@opus",
    "src10@opus",
    "M0",
    # Arm B
    "v42@standard",
    "v42@with-dm",
    # Arm C
    "cn-frontier-direct",
    "cn-budget-direct",
]


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def write_jsonl_atomic(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f"{path.suffix}.tmp.{os.getpid()}.{threading.get_ident()}")
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(path)


def load_split_items(
    split_name: str,
    *,
    config: dict[str, Any] | None = None,
    strata: list[str] | None = None,
    max_items: int | None = None,
) -> list[dict[str, Any]]:
    """Load items for a registered split or custom JSON file path."""
    cfg = config or load_config()
    if split_name in cfg.get("splits", {}):
        sp = cfg["splits"][split_name]
        data_path = REPO / sp["path"]
        raw = json.loads(data_path.read_text(encoding="utf-8"))
        items = list(raw.get("items") or [])
        if sp.get("filter_split"):
            items = [it for it in items if it.get("split") == sp["filter_split"]]
        if sp.get("filter_core64"):
            items = [it for it in items if it.get("core64") is True]
    else:
        data_path = Path(split_name)
        raw = json.loads(data_path.read_text(encoding="utf-8"))
        items = list(raw.get("items") or raw.get("chunks") or [])

    if strata:
        allowed = set(strata)
        items = [
            it
            for it in items
            if it.get("hard_stratum") in allowed or it.get("stratum") in allowed
        ]
    if max_items is not None:
        items = items[:max_items]
    return items


def run_single_arm(
    arm: str,
    item: dict[str, Any],
    *,
    chunk_index: int = 1,
    models: dict[str, str] | None = None,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
    dm_cache_dir: Path | str | None = DM.DEFAULT_DM_CACHE,
) -> dict[str, Any]:
    """Dispatch one chunk to Arm A, Arm B (v4.2), or Arm C (Chinese-Direct)."""
    cfg_models = models or load_config().get("models") or {}

    # Arm A — Base Chunk-Level Baselines
    if arm in ARM_A.BASELINE_ARMS:
        rec = ARM_A.run_baseline_arm(
            arm,
            item,
            models=cfg_models,
            cache_dir=cache_dir,
            dm_cache_dir=dm_cache_dir,
        )
        rec["arm"] = arm
        return rec

    # Arm B — Tibetan v4.2 Workflow
    if arm in ("v42@standard", "v42@with-dm"):
        use_dm = arm == "v42@with-dm"
        v42_cfg = ARM_B.V42RunConfig(
            short_name=str(item.get("work") or item.get("id") or "bo"),
            genre=str((item.get("work_metadata") or {}).get("inferred_school") or ""),
            use_dharmamitra=use_dm,
            search_quotes=False,
            models={
                "opus": cfg_models.get("opus", ARM_B.DEFAULT_V42_MODELS["opus"]),
                "gemini": cfg_models.get("argon_high", ARM_B.DEFAULT_V42_MODELS["gemini"]),
                "reviewer": cfg_models.get("opus", ARM_B.DEFAULT_V42_MODELS["reviewer"]),
            },
            cache_dir=cache_dir,
            dm_cache_dir=dm_cache_dir,
        )
        rec = ARM_B.translate_chunk_v42(
            item,
            config=v42_cfg,
            ledger=ARM_B.TermLedger(),
            chunk_index=chunk_index,
        )
        rec["arm"] = arm
        return rec

    # Arm C — Direct Application of Chinese E23 System to Tibetan
    if arm == "cn-frontier-direct":
        rec = ARM_C.translate_chunk_frontier(
            item,
            models={
                "opus": cfg_models.get("opus", ARM_C.DEFAULT_PRODUCTION_MODELS["opus"]),
                "argon": cfg_models.get("argon", ARM_C.DEFAULT_PRODUCTION_MODELS["argon"]),
                "flash": cfg_models.get("flash", ARM_C.DEFAULT_PRODUCTION_MODELS["flash"]),
            },
            cache_dir=cache_dir,
        )
        rec["arm"] = arm
        return rec

    if arm == "cn-budget-direct":
        rec = ARM_C.translate_chunk_budget(
            item,
            models={
                "argon": cfg_models.get("argon", ARM_C.DEFAULT_PRODUCTION_MODELS["argon"]),
                "carbon": cfg_models.get("carbon", ARM_C.DEFAULT_PRODUCTION_MODELS["carbon"]),
                "flash": cfg_models.get("flash", ARM_C.DEFAULT_PRODUCTION_MODELS["flash"]),
                "repair": cfg_models.get("argon", ARM_C.DEFAULT_PRODUCTION_MODELS["argon"]),
            },
            use_carbon=False,
            cache_dir=cache_dir,
        )
        rec["arm"] = arm
        return rec

    raise ValueError(f"Unsupported T02 arm {arm!r}; valid choices: {ALL_ARMS}")


def run_benchmark_arms(
    split_name: str,
    arms: list[str],
    items: list[dict[str, Any]],
    *,
    runs_dir: Path = RUNS_DIR,
    workers: int = 4,
    models: dict[str, str] | None = None,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
    dm_cache_dir: Path | str | None = DM.DEFAULT_DM_CACHE,
) -> dict[str, dict[str, Any]]:
    """Run requested arms with resumable atomic JSONL persistence and bounded concurrency."""
    split_dir = runs_dir / split_name
    split_dir.mkdir(parents=True, exist_ok=True)
    index_by_id = {it["id"]: idx for idx, it in enumerate(items, 1)}
    summary: dict[str, dict[str, Any]] = {}

    for arm in arms:
        out_path = split_dir / f"{arm}.jsonl"
        err_path = split_dir / f"{arm}.errors.jsonl"
        done = {
            r["id"]: r
            for r in read_jsonl(out_path)
            if r.get("id") and r.get("translation") and r.get("status") == "ok"
        }
        pending = [it for it in items if it["id"] not in done]
        lock = threading.Lock()
        errors: list[dict[str, Any]] = []
        new_count = 0
        t_arm = time.time()

        def _one(it: dict[str, Any], _arm: str = arm) -> dict[str, Any]:
            rec = run_single_arm(
                _arm,
                it,
                chunk_index=index_by_id[it["id"]],
                models=models,
                cache_dir=cache_dir,
                dm_cache_dir=dm_cache_dir,
            )
            rec["split"] = split_name
            return rec

        # Respect Dharmamitra rate limits (<=2 concurrent workers)
        max_w = min(2, workers) if ("dm" in arm) else max(1, workers)
        if pending:
            if max_w == 1:
                for it in pending:
                    try:
                        row = _one(it)
                        done[it["id"]] = row
                        new_count += 1
                        ordered = [done[x["id"]] for x in items if x["id"] in done]
                        write_jsonl_atomic(out_path, ordered)
                    except Exception as exc:  # noqa: BLE001
                        errors.append({"id": it["id"], "arm": arm, "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
            else:
                with cf.ThreadPoolExecutor(max_workers=max_w) as ex:
                    futs = {ex.submit(_one, it): it["id"] for it in pending}
                    for fut in cf.as_completed(futs):
                        iid = futs[fut]
                        try:
                            row = fut.result()
                            with lock:
                                done[iid] = row
                                new_count += 1
                                ordered = [done[x["id"]] for x in items if x["id"] in done]
                                write_jsonl_atomic(out_path, ordered)
                        except Exception as exc:  # noqa: BLE001
                            with lock:
                                errors.append({"id": iid, "arm": arm, "error": f"{type(exc).__name__}: {str(exc)[:300]}"})
        elif not out_path.exists():
            write_jsonl_atomic(out_path, [])

        if errors:
            write_jsonl_atomic(err_path, errors)
        elif err_path.exists():
            err_path.unlink()

        rows = [done[x["id"]] for x in items if x["id"] in done]
        avg_calls = round(sum(int(r.get("calls", 0)) for r in rows) / max(1, len(rows)), 2)
        total_cost = round(sum(float(r.get("cost_usd_nov2026", 0.0)) for r in rows), 4)
        tiers: dict[str, int] = {}
        for r in rows:
            if r.get("tier"):
                tiers[r["tier"]] = tiers.get(r["tier"], 0) + 1

        summary[arm] = {
            "new": new_count,
            "total": len(done),
            "target": len(items),
            "errors": len(errors),
            "avg_calls": avg_calls,
            "cost_usd_nov2026": total_cost,
            "tiers": tiers,
            "seconds": round(time.time() - t_arm, 2),
        }
        print(
            f"[T02:{split_name}] {arm:20s}: new={new_count:2d} total={len(done):2d}/{len(items)} "
            f"errs={len(errors)} avg_calls={avg_calls:.2f} cost=${total_cost:.4f}",
            flush=True,
        )
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="T02 Classical Tibetan translation arm runner")
    ap.add_argument("--split", required=True, help="Split name (mitra-bo-wd, bo-gen-v1, bo-gen-v1-core64, bo-hard-v1) or JSON path")
    ap.add_argument("--arms", nargs="*", default=None, help=f"Arms to run (choices: {', '.join(ALL_ARMS)})")
    ap.add_argument("--strata", nargs="*", default=None, help="Optional filter to specific stratum/hard_stratum names")
    ap.add_argument("--max-items", type=int, default=None, help="Cap item count (e.g., for smoke tests)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    args = ap.parse_args(argv)

    B.load_dotenv()
    cfg = load_config()
    arms = args.arms or (cfg.get("splits", {}).get(args.split, {}).get("default_arms") or ALL_ARMS)
    items = load_split_items(args.split, config=cfg, strata=args.strata, max_items=args.max_items)
    run_benchmark_arms(args.split, arms, items, runs_dir=args.runs_dir, workers=args.workers, models=cfg.get("models"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
