"""Run directories and importers.

A run directory holds:
  items.jsonl               {id, lang, src, ref, ctx?, group?}
  systems/<name>.jsonl      {id, hyp}
  judges/<judge-slug>/...   outputs of `score` and `arena` for one judge
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path


def read_jsonl(p: Path) -> list[dict]:
    """Rows of a JSONL file. A last line cut off mid-write (an interrupted append) is dropped; a malformed line
    anywhere else is an error."""
    with open(p, encoding="utf-8") as f:
        lines = [line for line in f if line.strip()]
    rows = []
    for k, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            if k != len(lines) - 1 or line.endswith("\n"):
                raise
    return rows


def write_jsonl(p: Path, rows) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(p)


def append_jsonl(p: Path, row: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load_run(run: Path) -> tuple[dict[str, dict], dict[str, dict[str, str]]]:
    """(items by id, {system: {item_id: hyp}})."""
    items = {it["id"]: it for it in read_jsonl(run / "items.jsonl")}
    systems = {}
    for p in sorted((run / "systems").glob("*.jsonl")):
        systems[p.stem] = {r["id"]: r["hyp"] for r in read_jsonl(p) if r.get("hyp")}
    if not systems:
        raise SystemExit(f"{run}/systems/ has no <name>.jsonl files")
    return items, systems


def judge_dir(run: Path, spec: str) -> Path:
    return run / "judges" / spec.replace(":", "_").replace("/", "_")


def import_e12(e12_root: Path, out: Path, *, lang: str, split: str, arms: list[str] | None = None) -> dict:
    """chinese-workflow E12 chunk runs -> run directory. e12_root is the chinese-workflow checkout.
    `split` may name several E12 splits joined by commas ("dev,val,test"); each item keeps its own in `split`."""
    data = json.loads((e12_root / "data/processed/e12" / f"{lang}.json").read_text(encoding="utf-8"))
    splits = split.split(",")
    items = [it for it in data["items"] if it["split"] in splits]
    ids = {it["id"] for it in items}
    write_jsonl(out / "items.jsonl", [
        {"id": it["id"], "lang": it["lang"], "src": "\n".join(it["src"]), "ref": "\n".join(it["ref"]),
         "ctx": "\n".join(it.get("ctx_prev_src") or []), "group": it.get("work") or it.get("group"),
         "split": it["split"]}
        for it in items])
    runs = e12_root / "translation/experiments/E12-chunk-translation/runs"
    found = {}
    for d in sorted(runs.iterdir()):
        files = [d / f"{lang}-{sp}.jsonl" for sp in splits]
        if "@" not in d.name or d.name.startswith("_") or not all(f.exists() for f in files):
            continue
        if arms and d.name not in arms:
            continue
        rows = [{"id": r["id"], "hyp": r["translation"]} for f in files for r in read_jsonl(f)
                if r["id"] in ids and r.get("translation")]
        if rows:
            write_jsonl(out / "systems" / f"{d.name}.jsonl", rows)
            found[d.name] = len(rows)
    return {"items": len(items), "systems": found}


def import_mitra_zh(tsv: Path, out: Path, *, block: bool = False) -> dict:
    """MITRA-zh-eval zh2en_with_ids.tsv (columns incl. block_id, zh, en) -> items.jsonl (no systems).
    block=False: one item per sentence row. block=True: one item per paragraph block."""
    rows = list(csv.DictReader(open(tsv, encoding="utf-8"), delimiter="\t"))
    items = []
    if block:
        groups = defaultdict(list)
        for r in rows:
            groups[r["block_id"]].append(r)
        for bid, rs in groups.items():
            rs.sort(key=lambda r: int(r.get("block_pos") or 0))
            items.append({"id": f"zh:{bid}", "lang": "zh", "src": "\n".join(r["zh"] for r in rs),
                          "ref": "\n".join(r["en"] for r in rs), "group": rs[0].get("work", "")})
    else:
        for i, r in enumerate(rows):
            items.append({"id": f"zh:{r.get('block_id', '')}:{r.get('block_pos', i)}", "lang": "zh", "src": r["zh"],
                          "ref": r["en"], "group": r.get("work", "")})
    write_jsonl(out / "items.jsonl", items)
    return {"items": len(items)}
