"""Shared helpers for T01-eval-validation (T-EvalVal)."""

from __future__ import annotations

import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Sequence

HERE = Path(__file__).resolve().parent
REPO_BO = HERE.parents[2]
WORKSPACE = REPO_BO.parent
EVAL_SRC = WORKSPACE / "eval" / "src"
if str(EVAL_SRC) not in sys.path:
    sys.path.insert(0, str(EVAL_SRC))

from mitra_eval.data import read_jsonl  # noqa: E402
from mitra_eval.unsaturate import tibetan_syllables  # noqa: E402

FORBIDDEN_HELD_OUT_SPLITS = frozenset({
    "test",
    "mitra-bo-wd",
    "mitra-bo-wd-test",
    "bo-gen-v1",
    "bo-hard-v1",
})

# Empirically calibrated Tibetan ratio band (en_words / tib_syllables; median = 0.788 on e12/bo.json)
TIB_LEN_RATIO_MIN = 0.35
TIB_LEN_RATIO_MAX = 1.80


def load_config(path: Path | None = None) -> dict[str, Any]:
    p = path or (HERE / "config.json")
    return json.loads(p.read_text(encoding="utf-8"))


def slug(spec: str) -> str:
    return spec.replace(":", "_").replace("/", "_").replace("@", "__")


def family_of_judge(spec: str) -> str:
    s = spec.lower()
    if "claude" in s or s.startswith("anthropic:"):
        return "claude"
    if "gemini" in s or "argon" in s or "flash" in s or s.startswith("agy:"):
        return "gemini"
    if "openai:" in s or "gpt" in s:
        return "openai"
    return "other"


def _join_lines(v: Any) -> str:
    if isinstance(v, list):
        return "\n".join(str(x) for x in v)
    return str(v or "")


def normalize_item(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize a Tibetan chunk item (from bo-eval-val-v1 or e12/bo.json) into mitra_eval item shape."""
    src = _join_lines(raw.get("src", "")).strip()
    ref = _join_lines(raw.get("ref", "")).strip()
    ctx = raw.get("ctx")
    if not ctx and raw.get("ctx_prev_src"):
        prev = raw["ctx_prev_src"]
        ctx = "\n".join(str(x) for x in prev[-10:]) if isinstance(prev, list) else str(prev)
    work = str(raw.get("work") or raw.get("group") or raw.get("id", "").split(":")[0])
    n_syl = len(tibetan_syllables(src))
    ref_words = len(ref.split()) if ref else 0
    ratio = round(ref_words / max(1, n_syl), 3) if ref else None
    out: dict[str, Any] = {
        "id": str(raw["id"]),
        "lang": "bo",
        "work": work,
        "group": str(raw.get("group") or work),
        "split": str(raw.get("split") or "dev"),
        "stratum": str(raw.get("stratum") or ""),
        "src": src,
        "ref": ref,
        "ctx": str(ctx or ""),
        "tib_syllables": n_syl,
        "ref_words": ref_words,
        "words_per_syl": ratio,
        "flag_length": (ratio is not None) and (not TIB_LEN_RATIO_MIN <= ratio <= TIB_LEN_RATIO_MAX),
    }
    for extra in ("inline_variants", "source_footnotes", "apparatus_variants", "ledger",
                  "evidence_parallels", "commentary", "evidence_notes", "work_metadata"):
        if raw.get(extra):
            out[extra] = raw[extra]
    return out


def assert_no_held_out_leakage(items: Sequence[dict[str, Any]], *, allow_splits: set[str] | None = None) -> None:
    """Guardrail: T-EvalVal must NEVER touch held-out test, general unseen, or hard unseen splits."""
    bad = []
    for it in items:
        sp = str(it.get("split", "")).lower()
        if allow_splits is not None:
            if sp not in allow_splits:
                bad.append((it.get("id"), sp))
        elif sp in FORBIDDEN_HELD_OUT_SPLITS:
            bad.append((it.get("id"), sp))
    if bad:
        raise ValueError(f"Held-out split leakage detected in T-EvalVal items: {bad[:5]} (total {len(bad)})")


def load_bo_items(path: Path, *, allow_splits: set[str] | None = None) -> list[dict[str, Any]]:
    """Load and normalize Tibetan items from JSON or JSONL, enforcing zero held-out split leakage."""
    p = Path(path)
    if p.suffix == ".jsonl":
        raw_items = read_jsonl(p)
    else:
        data = json.loads(p.read_text(encoding="utf-8"))
        raw_items = data["items"] if isinstance(data, dict) else data
    items = [normalize_item(r) for r in raw_items]
    if allow_splits is not None:
        items = [it for it in items if it["split"].lower() in allow_splits]
    assert_no_held_out_leakage(items, allow_splits=allow_splits)
    return items


def load_hyps(path: Path) -> dict[str, str]:
    """Load `{id: translation}` from a JSONL file accepting either `hyp` or `translation`."""
    out: dict[str, str] = {}
    for r in read_jsonl(path):
        txt = r.get("hyp") or r.get("translation") or ""
        if txt and r.get("id"):
            out[str(r["id"])] = str(txt).strip()
    return out


def resolve_lexicon_dir(cfg: dict[str, Any], override: Path | None = None) -> Path | None:
    if override is not None:
        return override if override.exists() else None
    cand = REPO_BO / cfg["data_paths"]["lexicon_dir"]
    return cand if cand.exists() else None


def work_clustered_boot_ci(
    vals_by_work: dict[str, list[float]],
    *,
    boots: int = 2000,
    seed: int = 20261201,
) -> tuple[float, float] | None:
    keys = sorted(k for k, vs in vals_by_work.items() if vs)
    if not keys:
        return None
    rng = random.Random(seed)
    means = []
    for _ in range(boots):
        pick = [v for k in rng.choices(keys, k=len(keys)) for v in vals_by_work[k]]
        means.append(statistics.fmean(pick))
    means.sort()
    return round(means[int(0.025 * boots)], 4), round(means[min(boots - 1, int(0.975 * boots))], 4)


def paired_boot_ci(
    a_map: dict[str, float],
    b_map: dict[str, float],
    groups: dict[str, str],
    *,
    boots: int = 2000,
    seed: int = 20261201,
) -> dict[str, Any]:
    ids = sorted(set(a_map) & set(b_map))
    if not ids:
        return {"n": 0, "delta": None, "ci95": None}
    by_g: dict[str, list[float]] = defaultdict(list)
    for iid in ids:
        by_g[groups.get(iid, iid)].append(b_map[iid] - a_map[iid])
    all_d = [b_map[i] - a_map[i] for i in ids]
    ci = work_clustered_boot_ci(by_g, boots=boots, seed=seed)
    return {
        "n": len(ids),
        "delta": round(statistics.fmean(all_d), 2),
        "ci95": [round(ci[0], 2), round(ci[1], 2)] if ci else None,
    }


def pearson(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    if len(xs) < 2:
        return None
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = math.sqrt(sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))
    return round(num / den, 4) if den > 1e-12 else None
