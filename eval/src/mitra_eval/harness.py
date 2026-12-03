"""Glue between a translation experiment and the evaluator: a translation cache, system registration, splits by
work, and a source-only view of a run.

Each piece exists because of how optimizers and agents behave (docs/research/optimizer-integration.md):

  CachedTranslator   GEPA re-runs the parent on every minibatch. Without a translation cache the parent yields new
                     text each time, hence new judge calls and a moving baseline.
  make_splits        Reflection copies terms from train feedback into the prompt, so chunks of one work must not
                     sit on both sides of a split: split by `group`, never by item.
  source_view        An agent with file access to items.jsonl can read `ref`. Hand it this file instead; the
                     references stay with the evaluator process. Translators get items without `ref` for the same
                     reason.
  register_system    Outputs enter a run directory through one function that refuses to change an existing output
                     silently, so `meval compare` and the arena always judge what was registered.
"""

from __future__ import annotations

import hashlib
import json
import random
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable, Sequence

from mitra_eval.data import append_jsonl, read_jsonl, write_jsonl

FRACTIONS = {"train": 0.3, "val": 0.3, "test": 0.4}
SOURCE_KEYS = ("id", "lang", "src", "ctx")


def _sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def blind(item: dict) -> dict:
    """The item as a translator may see it: everything but the reference."""
    return {k: v for k, v in item.items() if k != "ref"}


# ------------------------------------------------------------------------------------------- items and splits


def split_ids(run_dir: Path, split: str | Sequence[str]) -> list[str]:
    p = Path(run_dir) / "splits.json"
    if not p.exists():
        raise FileNotFoundError(f"{p} missing: run `meval split {run_dir}` first")
    splits = json.loads(p.read_text(encoding="utf-8"))
    names = [split] if isinstance(split, str) else list(split)
    missing = [s for s in names if s not in splits]
    if missing:
        raise KeyError(f"no split {missing} in {p}; have {sorted(splits)}")
    return [i for s in names for i in splits[s]]


def load_items(run_dir: Path, split: str | Sequence[str] | None = None) -> list[dict]:
    """items.jsonl rows in file order, optionally only those of one or several splits."""
    items = read_jsonl(Path(run_dir) / "items.jsonl")
    if split is None:
        return items
    keep = set(split_ids(run_dir, split))
    return [it for it in items if it["id"] in keep]


def make_splits(run_dir: Path, *, fractions: dict[str, float] | None = None, seed: int = 0,
                force: bool = False) -> dict[str, list[str]]:
    """Write <run_dir>/splits.json {split: [ids]}, assigning whole groups (works; an item without `group` is its
    own). Groups are shuffled by `seed`, then each goes to the split furthest below its share of the items."""
    p = Path(run_dir) / "splits.json"
    if p.exists() and not force:
        raise FileExistsError(f"{p} exists; a new split would move held-out items (force=True to replace it)")
    fractions = fractions or FRACTIONS
    groups: dict[str, list[str]] = {}
    for it in read_jsonl(Path(run_dir) / "items.jsonl"):
        groups.setdefault(str(it.get("group") or it["id"]), []).append(it["id"])
    order = sorted(groups)
    random.Random(seed).shuffle(order)
    total = sum(len(v) for v in groups.values())
    want = {s: f / sum(fractions.values()) * total for s, f in fractions.items()}
    out: dict[str, list[str]] = {s: [] for s in fractions}
    for g in order:
        s = max(out, key=lambda s: want[s] - len(out[s]))  # ties go to the split named first
        out[s] += groups[g]
    out = {s: sorted(v) for s, v in out.items()}
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def splits_from_field(run_dir: Path, field: str = "split", *, force: bool = False) -> dict[str, list[str]]:
    """Write splits.json from a split each item already carries (an imported benchmark's own dev/val/test)."""
    p = Path(run_dir) / "splits.json"
    if p.exists() and not force:
        raise FileExistsError(f"{p} exists (force=True to replace it)")
    out: dict[str, list[str]] = {}
    for it in read_jsonl(Path(run_dir) / "items.jsonl"):
        if not it.get(field):
            raise ValueError(f"item {it['id']!r} has no {field!r}")
        out.setdefault(str(it[field]), []).append(it["id"])
    out = {s: sorted(v) for s, v in sorted(out.items())}
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def source_view(run_dir: Path, out_path: Path, *, split: str | Sequence[str] | None = None) -> int:
    """Write {id, lang, src, ctx} rows only: the file to hand to an agent or a harness."""
    rows = [{k: it.get(k, "") for k in SOURCE_KEYS} for it in load_items(run_dir, split)]
    write_jsonl(Path(out_path), rows)
    return len(rows)


# ------------------------------------------------------------------------------------------- translation cache


class CachedTranslator:
    """Wraps ``fn(candidate: dict[str, str], item: dict) -> str`` into ``(candidate, items) -> list[str]``, the
    shape MitraGEPAAdapter takes. Results are cached on disk by sha256(candidate) + item id + `tag` (name the task
    model and anything else that changes the output there). An item whose translation raised, or came back blank,
    yields "" and a row in `.errors`; failures are never cached, so the next call retries them."""

    def __init__(self, fn: Callable[[dict, dict], str], cache_dir: Path, *, tag: str, jobs: int = 4):
        self.fn, self.dir, self.tag, self.jobs = fn, Path(cache_dir), tag, max(1, jobs)
        self.hits = self.misses = 0
        self.errors: list[dict] = []
        self._lock = threading.Lock()

    def _path(self, cand: str, item_id: str) -> Path:
        key = _sha([cand, item_id, self.tag])
        return self.dir / key[:2] / f"{key}.json"

    def one(self, candidate: dict, item: dict) -> str:
        cand = _sha(candidate)
        path = self._path(cand, item["id"])
        if path.exists():
            with self._lock:
                self.hits += 1
            return json.loads(path.read_text(encoding="utf-8"))["hyp"]
        try:
            hyp, err = self.fn(dict(candidate), blind(item)), "empty translation"
        except Exception as e:  # noqa: BLE001  (a harness failure is data: it scores 0, it must not stop the run)
            hyp, err = "", f"{type(e).__name__}: {e}"
        with self._lock:
            self.misses += 1
            if not (hyp or "").strip():
                self.errors.append({"item": item["id"], "candidate": cand, "tag": self.tag, "error": err})
                return ""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".tmp{threading.get_ident()}")
        tmp.write_text(json.dumps({"hyp": hyp, "item": item["id"], "candidate": cand, "tag": self.tag},
                                  ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
        return hyp

    def __call__(self, candidate: dict, items: Sequence[dict]) -> list[str]:
        uniq = list({it["id"]: it for it in items}.values())  # a padded minibatch repeats items
        with ThreadPoolExecutor(max_workers=self.jobs) as ex:
            done = dict(zip((it["id"] for it in uniq), ex.map(lambda it: self.one(candidate, it), uniq)))
        return [done[it["id"]] for it in items]


# ------------------------------------------------------------------------------------------- systems


def _system_path(run_dir: Path, name: str) -> Path:
    if not name or "/" in name or name.startswith("."):
        raise ValueError(f"bad system name {name!r}")
    return Path(run_dir) / "systems" / f"{name}.jsonl"


def _system(path: Path) -> dict[str, str]:
    return {r["id"]: r["hyp"] for r in read_jsonl(path) if r.get("hyp")} if path.exists() else {}


def register_system(run_dir: Path, name: str, hyps: dict[str, str], *, overwrite: bool = False) -> Path:
    """Add outputs to <run_dir>/systems/<name>.jsonl. Raises ValueError if an id already has a different output
    (unless `overwrite`), and KeyError for an id that is not in items.jsonl; nothing is written in either case."""
    path, known = _system_path(run_dir, name), {it["id"] for it in read_jsonl(Path(run_dir) / "items.jsonl")}
    foreign = sorted(set(hyps) - known)
    if foreign:
        raise KeyError(f"not in {run_dir}/items.jsonl: {foreign[:5]}")
    have = _system(path)
    changed = sorted(i for i, h in hyps.items() if i in have and have[i] != h)
    if changed and not overwrite:
        raise ValueError(f"system {name!r} already has a different output for {changed[:5]}; pass overwrite=True")
    write_jsonl(path, [{"id": i, "hyp": h} for i, h in {**have, **hyps}.items() if h])
    return path


def run_system(run_dir: Path, name: str, translate_item: Callable[[dict], str], *, ids: Sequence[str] | None = None,
               jobs: int = 4) -> tuple[int, int]:
    """Translate the ids that system `name` lacks (all items by default) and append each result as it arrives, so
    an interrupted run resumes. `translate_item` gets the item without its reference. Returns (new, failed)."""
    path, items = _system_path(run_dir, name), {it["id"]: it for it in read_jsonl(Path(run_dir) / "items.jsonl")}
    have, lock, ok, bad = _system(path), threading.Lock(), 0, 0
    todo = [i for i in (ids if ids is not None else items) if i not in have]

    def one(iid: str) -> bool:
        try:
            hyp = translate_item(blind(items[iid]))
            if not (hyp or "").strip():
                raise ValueError("empty translation")
        except Exception as e:  # noqa: BLE001  (one failed item must not kill a long run; it stays missing)
            print(f"  failed {iid}: {str(e)[:300]}", file=sys.stderr)
            return False
        with lock:
            append_jsonl(path, {"id": iid, "hyp": hyp})
        return True

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
        for good in ex.map(one, todo):
            ok, bad = ok + good, bad + (not good)
    return ok, bad
