#!/usr/bin/env python3
"""Generate cached Tibetan baseline translations on bo-eval-val-v1 (dev/val reserve) for Val A/B/C."""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from _common import HERE as T01_DIR, REPO_BO, load_bo_items, load_config, load_hyps  # noqa: E402
from mitra_eval.backends import complete  # noqa: E402
from mitra_eval.data import append_jsonl  # noqa: E402
from mitra_eval.unsaturate import split_atomic_clauses  # noqa: E402

SYS_BO = (
    "You are a scholar-translator of Classical Tibetan Buddhist texts. "
    "Translate the Classical Tibetan passage faithfully and accurately into clear scholarly English. "
    "Output ONLY the English translation, with no commentary, notes, or markdown."
)
USR_BO = 'Translate this Classical Tibetan Buddhist passage into English:\n\n"""\n{src}\n"""'

SPECS = {
    "baseline@flash": "gemini:gemini-3.8-flash",
    "baseline@argon": "gemini:gemini-4-argon@medium",
    "baseline@sonnet": "claude-cli:sonnet",
    "baseline@opus": "claude-cli:claude-opus-5-5",
}

_DM_LOCK = threading.Lock()
_DM_LAST = 0.0


def _dm_post(tib: str, timeout: int = 90) -> str:
    global _DM_LAST
    token = os.environ.get("DM_AUTH_TOKEN", "")
    body = json.dumps({"input_tibetan": tib, "target_language": "english"}).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    for attempt in range(4):
        with _DM_LOCK:
            wait = 0.65 - (time.time() - _DM_LAST)
            if wait > 0:
                time.sleep(wait)
            _DM_LAST = time.time()
        req = urllib.request.Request(
            "https://dharmamitra.org/api-search/cat-translate/v1/translate",
            data=body, headers=headers,
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                d = json.loads(r.read().decode("utf-8"))
            txt = (d.get("translation") or "").strip()
            if txt:
                return txt
        except Exception:
            time.sleep(2.0 * (attempt + 1))
    raise RuntimeError("Dharmamitra MT failed after retries")


def translate_dm(src: str) -> str:
    try:
        return _dm_post(src)
    except Exception:
        # Shad-split fallback for long passages
        parts = split_atomic_clauses(src, max_clauses=6)
        return " ".join(_dm_post(p) for p in parts)


def run_arm(arm: str, items: list[dict], out_dir: Path, jobs: int) -> tuple[int, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{arm}.jsonl"
    have = load_hyps(out) if out.exists() else {}
    todo = [it for it in items if it["id"] not in have]
    print(f"[gen] {arm}: {len(todo)} pending ({len(have)} done)", flush=True)
    if not todo:
        return 0, 0

    lock = threading.Lock()
    ok = bad = 0

    def one(it):
        t0 = time.time()
        if arm == "baseline@dm":
            hyp = translate_dm(it["src"])
        else:
            c = complete(SPECS[arm], SYS_BO, USR_BO.format(src=it["src"]))
            hyp = c.text.strip()
        return {"id": it["id"], "arm": arm, "hyp": hyp, "secs": round(time.time() - t0, 2)}

    max_w = 2 if arm == "baseline@dm" else jobs
    with cf.ThreadPoolExecutor(max_workers=max_w) as ex:
        futs = {ex.submit(one, it): it for it in todo}
        for f in cf.as_completed(futs):
            try:
                row = f.result()
                with lock:
                    append_jsonl(out, row)
                    ok += 1
            except Exception as e:
                with lock:
                    bad += 1
                print(f"  FAILED {arm} {futs[f]['id']}: {str(e)[:200]}", file=sys.stderr, flush=True)
    print(f"[gen] {arm}: +{ok} ok, {bad} failed", flush=True)
    return ok, bad


def main() -> int:
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--items", type=Path, default=REPO_BO / cfg["data_paths"]["eval_val_items"])
    ap.add_argument("--out-dir", type=Path, default=T01_DIR / "runs" / "val-c" / "systems")
    ap.add_argument("--arms", nargs="+", default=["baseline@dm", "baseline@flash", "baseline@argon", "baseline@sonnet", "baseline@opus"])
    ap.add_argument("--split", choices=["dev", "all"], default="dev")
    ap.add_argument("--jobs", type=int, default=6)
    args = ap.parse_args()

    all_items = load_bo_items(args.items)
    dev_items = [it for it in all_items if it["split"] == "dev"]
    targets = dev_items if args.split == "dev" else all_items

    with cf.ThreadPoolExecutor(max_workers=len(args.arms)) as ex:
        futs = [
            ex.submit(run_arm, arm, all_items if arm == "baseline@opus" else targets, args.out_dir, args.jobs)
            for arm in args.arms
        ]
        for f in futs:
            f.result()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
