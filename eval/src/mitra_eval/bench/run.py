"""Run one judge method with one judge model over a challenge set.

Results go to <bench>/results/<method>@<judge-slug>.jsonl, append-only and resumable. A pointwise method judges
every row once (the base and each variant). A pairwise method judges (base, variant) in both orders.
"""

from __future__ import annotations

import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from mitra_eval import methods
from mitra_eval.backends import complete as _complete
from mitra_eval.data import append_jsonl, read_jsonl


QUOTA = re.compile(r"RESOURCE_EXHAUSTED|quota reached|rate.?limit|usage limit", re.I)


class QuotaExhausted(RuntimeError):
    """The backend's quota is spent. Finished judgments are saved; the run resumes where it stopped."""


def slug(spec: str) -> str:
    return spec.replace(":", "_").replace("/", "_")


def result_path(bench: Path, method: str, spec: str) -> Path:
    return bench / "results" / f"{method}@{slug(spec)}.jsonl"


def load(bench: Path) -> tuple[dict[str, dict], list[dict]]:
    """Items and challenge rows, without the rows a reviewer marked invalid (bench/audit/*.jsonl)."""
    from mitra_eval.bench.build import invalid_ids
    items = {it["id"]: it for it in read_jsonl(bench / "items.jsonl")}
    bad = invalid_ids(bench)
    return items, [r for r in read_jsonl(bench / "challenge.jsonl") if r["id"] not in bad]


class _Meter:
    """Wraps a completion function and adds up what one judgment cost (a method may make several calls)."""

    def __init__(self, complete):
        self.complete, self.local = complete, threading.local()

    def start(self):
        self.local.u = {"calls": 0, "in_tok": 0, "out_tok": 0, "secs": 0.0, "fresh": 0}

    def __call__(self, spec, system, user, **kw):
        c = self.complete(spec, system, user, **kw)
        u = getattr(self.local, "u", None)
        if u is not None:
            u["calls"] += 1
            u["in_tok"] += getattr(c, "input_tokens", 0) or 0
            u["out_tok"] += getattr(c, "output_tokens", 0) or 0
            u["secs"] += getattr(c, "seconds", 0.0) or 0.0
            u["fresh"] += 0 if getattr(c, "cached", False) else 1
        return c

    def usage(self) -> dict:
        u = dict(self.local.u)
        u["secs"] = round(u["secs"], 2)
        return u


def select(rows: list[dict], *, split: str | None = None, classes: list[str] | None = None,
           limit: int | None = None) -> list[dict]:
    """Rows of one split, optionally only some classes (the base rows always stay) and the first N items."""
    rows = [r for r in rows if split is None or r["split"] == split
            or (split == "all" and r["split"] in ("dev", "test"))]  # "all" = the two halves of the main set
    if limit:
        keep = set(sorted({r["item"] for r in rows})[:limit])
        rows = [r for r in rows if r["item"] in keep]
    if classes:
        rows = [r for r in rows if r["class"] == "base" or r["class"] in classes]
    return rows


def run(bench: Path, method: str, spec: str, *, split: str | None = "dev", classes: list[str] | None = None,
        limit: int | None = None, sample: int = 0, jobs: int = 4, complete=_complete,
        dry_run: bool = False) -> tuple[int, int]:
    m = methods.get(method)
    items, rows = load(bench)
    rows = select(rows, split=split, classes=classes, limit=limit)
    base = {r["item"]: r for r in rows if r["class"] == "base"}
    out = result_path(bench, method, spec)
    pv = methods.version(method)
    done = [r for r in (read_jsonl(out) if out.exists() else []) if r.get("pv", pv) == pv]  # this prompt's rows
    meter = _Meter(complete)

    if m.kind == methods.POINT:
        have = {(r["id"], r.get("sample", 0)) for r in done}
        tasks = [(r, None) for r in rows if (r["id"], sample) not in have]
    else:
        have = {(r["id"], r["first"], r.get("sample", 0)) for r in done}
        tasks = [(r, first) for r in rows if r["class"] != "base" for first in ("base", "var")
                 if (r["id"], first, sample) not in have]
    print(f"bench {method} @ {spec}: {len(tasks)} judgments to run ({len(done)} already in {out.name})",
          file=sys.stderr)
    if dry_run:
        return len(tasks), 0

    stop = threading.Event()

    def one(task):
        if stop.is_set():
            raise QuotaExhausted("not started: the quota ran out")
        try:
            return judge_one(task)
        except Exception as e:
            if QUOTA.search(str(e)):
                stop.set()
            raise

    def judge_one(task):
        r, first = task
        it = items[r["item"]]
        meter.start()
        t0 = time.time()
        common = {"id": r["id"], "item": r["item"], "split": r["split"], "class": r["class"], "role": r["role"],
                  "sample": sample, "method": method, "judge": spec, "pv": pv}
        if first is None:
            v = m.fn(it, r["text"], spec, sample=sample, complete=meter)
            row = {**common, **{k: v[k] for k in m.signals if k in v},
                   "n_errors": len(v["errors"]) if "errors" in v else None,
                   "errors": v.get("errors"), "flags": v.get("flags")}
        else:
            b = base[r["item"]]["text"]
            h1, h2 = (b, r["text"]) if first == "base" else (r["text"], b)
            v = m.fn(it, h1, h2, spec, sample=sample, complete=meter)
            sb, sv = (v["score_1"], v["score_2"]) if first == "base" else (v["score_2"], v["score_1"])
            row = {**common, "first": first, "score_base": sb, "score_var": sv, "why": v.get("why")}
        return {**row, **meter.usage(), "wall": round(time.time() - t0, 2)}

    ok = bad = 0
    ex = ThreadPoolExecutor(max_workers=jobs)
    futs = {ex.submit(one, t): t for t in tasks}
    try:
        for f in as_completed(futs):
            try:
                append_jsonl(out, f.result())
                ok += 1
            except Exception as e:  # noqa: BLE001  (one failed judgment must not kill a long run)
                bad += 1
                print(f"  failed {futs[f][0]['id']}: {str(e)[:300]}", file=sys.stderr)
                if QUOTA.search(str(e)):  # every later call would fail the same way: stop instead of churning
                    raise QuotaExhausted(f"{spec}: quota exhausted after {ok} new judgments; rerun to resume") from e
            if (ok + bad) % 25 == 0 or ok + bad == len(futs):
                print(f"  {ok + bad}/{len(futs)} done, {bad} failed", file=sys.stderr, flush=True)
    finally:
        ex.shutdown(wait=True, cancel_futures=True)
    return ok, bad
