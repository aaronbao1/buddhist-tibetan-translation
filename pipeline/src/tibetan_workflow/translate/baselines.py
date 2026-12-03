"""Arm A — Base Chunk-Level Baselines for Classical Tibetan (exact E23/E24 analogue).

Supported baseline arms:
  - `baseline@dm`          Dharmamitra production MT (`cat-translate` REST API, `input_tibetan`)
  - `0shot@flash`          Raw Gemini 3.8 Flash (0-shot)
  - `src10@flash`          Raw Gemini 3.8 Flash (+ctx `prev10` Tibetan)
  - `0shot@argon`          Raw Gemini 4 Argon `@medium` (0-shot)
  - `src10@argon`          Raw Gemini 4 Argon `@medium` (+ctx `prev10` Tibetan)
  - `src10@argon-high`     Raw Gemini 4 Argon `@high` (+ctx `prev10` Tibetan; isolates v4.2 thinking level)
  - `0shot@sonnet`         Raw Claude Sonnet (0-shot)
  - `src10@sonnet`         Raw Claude Sonnet (+ctx `prev10` Tibetan)
  - `0shot@opus`           Raw Claude Opus 5.5 (0-shot)
  - `M0` / `src10@opus`    Raw Claude Opus 5.5 (+ctx `prev10` Tibetan)
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from tibetan_workflow.clients import dharmamitra_bo as DM
from tibetan_workflow.context.chunk_context import build_src10_context
from tibetan_workflow.llm.backends import DEFAULT_CACHE
from tibetan_workflow.translate import core

DEFAULT_BASELINE_MODELS: dict[str, str] = {
    "opus": "claude-cli:claude-opus-5-5",
    "sonnet": "claude-cli:sonnet",
    "argon": "gemini:gemini-4-argon@medium",
    "argon_high": "gemini:gemini-4-argon@high",
    "flash": "gemini:gemini-3.8-flash@high",
}

BASELINE_ARMS: dict[str, tuple[str, bool]] = {
    # arm_name: (model_key_or_dm, use_src10_context)
    "baseline@dm": ("dm", False),
    "0shot@flash": ("flash", False),
    "src10@flash": ("flash", True),
    "baseline@flash": ("flash", True),
    "0shot@argon": ("argon", False),
    "src10@argon": ("argon", True),
    "baseline@argon": ("argon", True),
    "src10@argon-high": ("argon_high", True),
    "0shot@sonnet": ("sonnet", False),
    "src10@sonnet": ("sonnet", True),
    "baseline@sonnet": ("sonnet", True),
    "0shot@opus": ("opus", False),
    "src10@opus": ("opus", True),
    "baseline@opus": ("opus", True),
    "M0": ("opus", True),
}


def run_baseline_arm(
    arm: str,
    item: dict[str, Any],
    *,
    models: dict[str, str] | None = None,
    cache_dir: Path | str | None = DEFAULT_CACHE,
    dm_cache_dir: Path | str | None = DM.DEFAULT_DM_CACHE,
    sample: int = 0,
) -> dict[str, Any]:
    """Execute one Arm A baseline on a Tibetan chunk and return a unified output record."""
    if arm not in BASELINE_ARMS:
        raise ValueError(f"Unknown Arm A baseline {arm!r}; valid choices: {sorted(BASELINE_ARMS)}")

    m = {**DEFAULT_BASELINE_MODELS, **(models or {})}
    model_key, use_ctx = BASELINE_ARMS[arm]
    t0 = time.time()
    usage = core.new_usage()

    if model_key == "dm":
        src = core.source_text(item)
        tr, meta = DM.translate_tibetan(src, cache_dir=dm_cache_dir)
        usage["calls"] = int(meta.get("calls", 0))
        usage["calls_by_model"] = dict(meta.get("calls_by_model") or {})
        return core.finalize_record(
            item,
            arm,
            tr,
            usage,
            seconds=time.time() - t0,
            extra={
                "spec": "dharmamitra:cat-translate",
                "dm_status": meta.get("status"),
                "dm_split_fallback": bool(meta.get("split_fallback")),
                "context_mode": "0shot",
            },
        )

    spec = m[model_key]
    ctx = build_src10_context(item) if use_ctx else None
    text, comp = core.translate_single(
        item,
        spec,
        context=ctx,
        sample=sample,
        cache_dir=cache_dir,
        tag=f"armA:{arm}:{item.get('id', '')}",
    )
    core.record_completion_usage(usage, spec, comp)
    return core.finalize_record(
        item,
        arm,
        text,
        usage,
        seconds=time.time() - t0,
        extra={
            "spec": spec,
            "cached": comp.cached,
            "context_mode": "src10" if (use_ctx and ctx) else "0shot",
        },
    )
