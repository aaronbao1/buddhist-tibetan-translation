"""Shared chunk-level translation helpers, metrics, and hygiene checks."""

from __future__ import annotations

import hashlib
import random
import re
from collections import Counter
from typing import Any

from tibetan_workflow.llm import backends as B
from tibetan_workflow.llm.backends import DEFAULT_CACHE, Completion, compute_cost_usd
from tibetan_workflow.segment.tibetan_chunker import count_tibetan_syllables

LANG_NAME = {"bo": "Classical Tibetan", "zh": "Classical Chinese (Buddhist)"}
SRC_NAME = {"bo": "Tibetan", "zh": "Chinese"}

# Minimal Forgues / BDRC PROMPT_V1 baseline contract (matches chinese_workflow.translate.core).
BASELINE_SYSTEM = {
    "bo": "Translate Classical Tibetan source text into English. Return only the English translation text.",
    "zh": "Translate Classical Chinese (Buddhist) source text into English. Return only the English translation text.",
}
BASELINE_USER = (
    "Translate the {src} source into English. Do not include commentary unless the source demands it. "
    "Do not mention being an AI. Do not include the {src} source in the output. Return only the English "
    "translation text.\n\n{source_text}"
)
CONTEXT_USER = (
    "The material in <context> is reference material to help you translate; do not translate it. "
    "Translate only the {src} text in <source> into English. Do not include commentary unless the source "
    "demands it. Do not mention being an AI. Do not include the {src} source in the output. Return only "
    "the English translation text.\n\n{context}\n\n<source>\n{source_text}\n</source>"
)

_TAG_RE = re.compile(r"<translation>(.*?)</translation>", re.S)
_LEAD_LABEL_RE = re.compile(r"^\s*(?:\*\*)?(?:English )?Translation:?(?:\*\*)?\s*", re.I)

NON_TRANSLATION_RE = re.compile(
    r"(?i)(safety classifier|my previous (response|answer)|that response was (stopped|cut)|"
    r"(can['’]?t|cannot|won['’]?t|unable to) (provide|complete|produce|resume|reproduce|continue)[^.]{0,40}"
    r"(translation|passage|response|answer|it again)|try resubmitting|as an ai\b|"
    r"i['’]?ve stopped that|won['’]?t regenerate|send a different passage|"
    r"how you['’]?d (like|prefer) (me )?to (handle|proceed))"
)


def source_text(item: dict[str, Any]) -> str:
    """Return canonical joined source text of an item."""
    raw = item.get("src") or ""
    if isinstance(raw, list):
        return "\n".join(str(s) for s in raw)
    return str(raw)


def clean(text: str) -> str:
    """Extract translation text from `<translation>...</translation>` if present and strip leading label."""
    s = (text or "").strip()
    m = _TAG_RE.search(s)
    t = m.group(1) if m else s
    t = _LEAD_LABEL_RE.sub("", t.strip())
    return t.strip()


def non_translation(text: str) -> bool:
    """True when `text` looks like a short refusal or meta-conversational response rather than a translation."""
    s = (text or "").strip()
    return bool(s) and bool(NON_TRANSLATION_RE.search(s)) and len(s) < 600


def word_ratio(hyp: str, base: str) -> float:
    """English word-count ratio `len(hyp.split()) / max(1, len(base.split()))`."""
    return len((hyp or "").split()) / max(1, len((base or "").split()))


def integrate_order(item_id: str, n: int) -> list[int]:
    """Deterministic hash-seeded permutation of `0..n-1` so no model draft is always shown first."""
    order = list(range(n))
    seed = int(hashlib.sha256(str(item_id).encode("utf-8")).hexdigest()[:12], 16)
    random.Random(seed).shuffle(order)
    return order


def _char_ngrams(s: str, n: int) -> Counter:
    norm = re.sub(r"\s+", " ", s or "")
    return Counter(norm[i : i + n] for i in range(max(0, len(norm) - n + 1)))


def _word_ngrams(s: str, n: int) -> Counter:
    w = re.findall(r"\w+|[^\w\s]", (s or "").lower())
    return Counter(tuple(w[i : i + n]) for i in range(max(0, len(w) - n + 1)))


def chrfpp(hyp: str, ref: str, beta: float = 2.0) -> float:
    """chrF++ (Popović 2017): char n-grams 1–6 + word n-grams 1–2, F-beta averaged over orders (0–100)."""
    scores: list[float] = []
    for n in range(1, 7):
        h, r = _char_ngrams(hyp, n), _char_ngrams(ref, n)
        if not h or not r:
            continue
        m = sum((h & r).values())
        p, rc = m / sum(h.values()), m / sum(r.values())
        scores.append(0.0 if (p + rc) == 0 else (1 + beta**2) * p * rc / (beta**2 * p + rc))
    for n in (1, 2):
        h, r = _word_ngrams(hyp, n), _word_ngrams(ref, n)
        if not h or not r:
            continue
        m = sum((h & r).values())
        p, rc = m / sum(h.values()), m / sum(r.values())
        scores.append(0.0 if (p + rc) == 0 else (1 + beta**2) * p * rc / (beta**2 * p + rc))
    return 100.0 * sum(scores) / len(scores) if scores else 0.0


def new_usage() -> dict[str, Any]:
    return {
        "calls": 0,
        "calls_by_model": {},
        "input_tokens": 0,
        "output_tokens": 0,
        "thoughts_tokens": 0,
        "tokens_by_model": {},
    }


def record_completion_usage(usage: dict[str, Any], spec: str, c: Completion) -> None:
    th = int((c.meta or {}).get("thoughts_tokens", 0) or 0)
    usage["calls"] += 1
    usage["calls_by_model"][spec] = usage["calls_by_model"].get(spec, 0) + 1
    usage["input_tokens"] += int(c.input_tokens or 0)
    usage["output_tokens"] += int(c.output_tokens or 0)
    usage["thoughts_tokens"] += th
    cur = usage["tokens_by_model"].setdefault(spec, {"input": 0, "output": 0, "thoughts": 0})
    cur["input"] += int(c.input_tokens or 0)
    cur["output"] += int(c.output_tokens or 0)
    cur["thoughts"] += th


def merge_usage(acc: dict[str, Any], meta: dict[str, Any]) -> None:
    acc["calls"] += int(meta.get("calls", 0) or 0)
    acc["input_tokens"] += int(meta.get("input_tokens", 0) or 0)
    acc["output_tokens"] += int(meta.get("output_tokens", 0) or 0)
    acc["thoughts_tokens"] += int(meta.get("thoughts_tokens", 0) or 0)
    for m, n in (meta.get("calls_by_model") or {}).items():
        acc["calls_by_model"][m] = acc["calls_by_model"].get(m, 0) + int(n)
    for m, t in (meta.get("tokens_by_model") or {}).items():
        cur = acc["tokens_by_model"].setdefault(m, {"input": 0, "output": 0, "thoughts": 0})
        cur["input"] += int(t.get("input", t.get("input_tokens", 0)) or 0)
        cur["output"] += int(t.get("output", t.get("output_tokens", 0)) or 0)
        cur["thoughts"] += int(t.get("thoughts", t.get("thoughts_tokens", 0)) or 0)


def finalize_record(
    item: dict[str, Any],
    arm: str,
    translation: str,
    usage: dict[str, Any],
    *,
    seconds: float = 0.0,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a canonical unified JSONL output record shared by Arms A, B, and C."""
    src = source_text(item)
    syls = max(1, count_tibetan_syllables(src))
    text = (translation or "").strip()
    words = len(text.split())
    nov, dec = compute_cost_usd(usage.get("tokens_by_model") or {})
    rec: dict[str, Any] = {
        "id": item.get("id", ""),
        "lang": item.get("lang", "bo"),
        "arm": arm,
        "method": arm,
        "translation": text,
        "status": "ok" if text and not non_translation(text) else "non_translation",
        "calls": int(usage.get("calls", 0)),
        "calls_by_model": dict(usage.get("calls_by_model") or {}),
        "input_tokens": int(usage.get("input_tokens", 0)),
        "output_tokens": int(usage.get("output_tokens", 0)),
        "thoughts_tokens": int(usage.get("thoughts_tokens", 0)),
        "tokens_by_model": dict(usage.get("tokens_by_model") or {}),
        "model_usage": {
            spec: {
                "input_tokens": int(t.get("input", 0)),
                "output_tokens": int(t.get("output", 0)),
                "thoughts_tokens": int(t.get("thoughts", 0)),
            }
            for spec, t in (usage.get("tokens_by_model") or {}).items()
        },
        "seconds": round(seconds, 3),
        "cost_usd_nov2026": nov,
        "cost_usd_dec2026": dec,
        "chars": len(text),
        "words": words,
        "syllables_src": syls,
        "words_per_syl": round(words / syls, 4),
    }
    if item.get("hard_stratum"):
        rec["hard_stratum"] = item["hard_stratum"]
    if item.get("stratum"):
        rec["stratum"] = item["stratum"]
    if extra:
        rec.update(extra)
    return rec


def render_baseline_user(item: dict[str, Any], context: str | None = None) -> str:
    lang = item.get("lang", "bo")
    src_name = SRC_NAME.get(lang, "Tibetan")
    if context and context.strip():
        return CONTEXT_USER.format(src=src_name, context=context.strip(), source_text=source_text(item))
    return BASELINE_USER.format(src=src_name, source_text=source_text(item))


def translate_single(
    item: dict[str, Any],
    spec: str,
    *,
    system: str | None = None,
    context: str | None = None,
    user: str | None = None,
    sample: int = 0,
    cache_dir: Any = DEFAULT_CACHE,
    tag: str = "",
) -> tuple[str, Completion]:
    lang = item.get("lang", "bo")
    sys_prompt = system if system is not None else BASELINE_SYSTEM.get(lang, BASELINE_SYSTEM["bo"])
    u = user if user is not None else render_baseline_user(item, context)
    c = B.complete(
        spec,
        sys_prompt,
        u,
        sample=sample,
        cache_dir=cache_dir,
        tag=tag or f"translate:{item.get('id', '')}",
    )
    return clean(c.text), c
