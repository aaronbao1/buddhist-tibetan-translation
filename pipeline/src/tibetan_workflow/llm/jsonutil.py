"""Robust JSON extraction from LLM replies."""

from __future__ import annotations

import json
import re
from typing import Any

_FENCE_RE = re.compile(r"```(?:json)?\s*\n?(.*?)\n?\s*```", re.S | re.I)


def extract_json(text: str) -> Any:
    """Extract and parse the first valid JSON object or array from an LLM reply.

    Handles markdown code fences, leading/trailing prose, and nested braces.
    Raises ValueError if no valid JSON can be parsed.
    """
    if not text or not text.strip():
        raise ValueError("Empty reply; no JSON found.")
    s = text.strip()

    # 1. Direct parse
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        pass

    # 2. Markdown code fence(s)
    for m in _FENCE_RE.finditer(s):
        candidate = m.group(1).strip()
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue

    # 3. Balanced brace/bracket scan using JSONDecoder.raw_decode
    decoder = json.JSONDecoder()
    for idx, ch in enumerate(s):
        if ch in "{[":
            try:
                obj, _ = decoder.raw_decode(s[idx:])
                return obj
            except json.JSONDecodeError:
                continue

    raise ValueError(f"Could not extract valid JSON from reply: {s[:200]!r}")
