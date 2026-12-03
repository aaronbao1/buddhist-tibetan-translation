"""Dharmamitra REST API client for Classical Tibetan (cat-translate & primary quotation search).

Implements v4.2 Part 3.2 (Tibetan MT witness) and Part 3.3 (Tibetan quotation search):
  - Endpoint 1: POST https://dharmamitra.org/api-search/cat-translate/v1/translate
    Body: {"input_tibetan": CHUNK, "target_language": "english"}
  - Endpoint 2: POST https://dharmamitra.org/api-search/primary/
    Body: {"search_input": QUOTED_TIBETAN, "input_encoding": "tibetan", "search_type": "regular",
           "filter_source_language": "bo", "filter_target_language": "all",
           "do_ranking": false, "max_depth": 30}

Features:
  - Optional Bearer token read from `DM_AUTH_TOKEN` environment variable (empty by default).
  - Process-wide rate limiter capped at <= 2 requests/sec (`MIN_GAP = 0.50s`).
  - Atomic disk cache keyed by SHA-256 of `(url, body)`.
  - Exponential backoff on HTTP 429 / 500 / 502 / 503 / 504 / 524 with `Retry-After` support.
  - Automatic shad-split fallback when a long chunk fails or exceeds safe request length.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DM_CAT_TRANSLATE_URL = "https://dharmamitra.org/api-search/cat-translate/v1/translate"
DM_PRIMARY_SEARCH_URL = "https://dharmamitra.org/api-search/primary/"
DEFAULT_DM_CACHE = Path(os.environ.get("TW_DM_CACHE", Path.home() / ".cache" / "tibetan-workflow" / "dm"))
DEFAULT_AUTH_TOKEN = ""
USER_AGENT = "tibetan-workflow/0.1"

MIN_GAP_SECONDS = 0.50  # <= 2 requests/second
_RATE_LOCK = threading.Lock()
_LAST_REQ = [0.0]

_SHAD_BREAK_RE = re.compile(r"(?<=[།༎༔])(?![།༎༔])\s*|\n+")


class DmError(RuntimeError):
    """Raised when a Dharmamitra REST request fails after retries."""


def _rate_limit() -> None:
    with _RATE_LOCK:
        now = time.time()
        wait = MIN_GAP_SECONDS - (now - _LAST_REQ[0])
        if wait > 0:
            time.sleep(wait)
        _LAST_REQ[0] = time.time()


def _auth_token(token: str | None = None) -> str:
    if token is not None:
        return token
    return os.environ.get("DM_AUTH_TOKEN", DEFAULT_AUTH_TOKEN)


def http_json(
    url: str,
    body: dict[str, Any],
    *,
    cache_dir: Path | str | None = DEFAULT_DM_CACHE,
    auth_token: str | None = None,
    timeout: int = 90,
    tries: int = 4,
) -> Any:
    """Rate-limited, disk-cached JSON POST to Dharmamitra endpoints with retry/backoff."""
    key = hashlib.sha256(json.dumps([url, body], ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    cpath = (Path(cache_dir) / key[:2] / f"{key}.json") if cache_dir is not None else None
    if cpath is not None and cpath.exists():
        return json.loads(cpath.read_text(encoding="utf-8"))

    headers = {
        "Content-Type": "application/json",
        "User-Agent": USER_AGENT,
    }
    tok = _auth_token(auth_token)
    if tok:
        headers["Authorization"] = f"Bearer {tok}"

    err: str | None = None
    data_bytes = json.dumps(body, ensure_ascii=False).encode("utf-8")
    for attempt in range(max(1, tries)):
        _rate_limit()
        req = urllib.request.Request(url, data=data_bytes, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                parsed = json.loads(resp.read().decode("utf-8"))
            if cpath is not None:
                cpath.parent.mkdir(parents=True, exist_ok=True)
                tmp = cpath.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
                tmp.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
                tmp.replace(cpath)
            return parsed
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
            retryable = e.code in (429, 500, 502, 503, 504, 524)
            if not retryable or (e.code == 500 and attempt >= 1):
                break
            ra = e.headers.get("Retry-After") if e.headers else None
            if ra and ra.replace(".", "", 1).isdigit():
                sleep_s = float(ra) + random.uniform(0.1, 0.8)
            else:
                sleep_s = min(20.0, (2.0 * (2**attempt)) * random.uniform(0.6, 1.4))
            if attempt + 1 < tries:
                time.sleep(sleep_s)
        except (urllib.error.URLError, OSError, json.JSONDecodeError) as e:
            err = repr(e)[:200]
            if attempt + 1 < tries:
                time.sleep(min(20.0, (2.0 * (2**attempt)) * random.uniform(0.6, 1.4)))
    raise DmError(f"{url}: {err}")


def split_tibetan_for_dm(text: str, *, max_chars: int = 380) -> list[str]:
    """Split a long Tibetan passage at shad (`།`/`༎`/`༔`) boundaries for safe Dharmamitra retries."""
    s = (text or "").strip()
    if not s or len(s) <= max_chars:
        return [s] if s else []
    units = [u.strip() for u in _SHAD_BREAK_RE.split(s) if u.strip()]
    if len(units) <= 1:
        # Fallback: split on tsheg (`་`) near max_chars
        out: list[str] = []
        cur = ""
        for syl in re.split(r"(?<=་)", s):
            if cur and len(cur) + len(syl) > max_chars:
                out.append(cur.strip())
                cur = syl
            else:
                cur += syl
        if cur.strip():
            out.append(cur.strip())
        return out

    chunks: list[str] = []
    cur = ""
    for u in units:
        sep = " " if cur else ""
        if cur and len(cur) + len(sep) + len(u) > max_chars:
            chunks.append(cur.strip())
            cur = u
        else:
            cur = f"{cur}{sep}{u}" if cur else u
    if cur.strip():
        chunks.append(cur.strip())
    return chunks


def _extract_translation_field(resp: Any) -> str:
    if isinstance(resp, dict):
        for key in ("translation", "output", "result", "text"):
            val = resp.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
        if isinstance(resp.get("translations"), list) and resp["translations"]:
            return " ".join(str(x).strip() for x in resp["translations"] if str(x).strip()).strip()
    if isinstance(resp, str):
        return resp.strip()
    return ""


def translate_tibetan(
    text: str,
    *,
    cache_dir: Path | str | None = DEFAULT_DM_CACHE,
    auth_token: str | None = None,
    timeout: int = 90,
    tries: int = 4,
    max_single_chars: int = 900,
    allow_shad_split_fallback: bool = True,
) -> tuple[str, dict[str, Any]]:
    """Translate Classical Tibetan via Dharmamitra `cat-translate`, with shad-split fallback.

    Returns `(translation_text, metadata)`. Never raises on API errors when fallback is exhausted:
    returns `("", {"status": "error", "error": ...})` so pipelines degrade gracefully per v4.2 §1.14.
    """
    src = (text or "").strip()
    if not src:
        return "", {
            "model": "dharmamitra:cat-translate",
            "status": "empty_source",
            "calls": 0,
            "calls_by_model": {},
            "split_fallback": False,
        }

    t0 = time.time()
    calls = 0

    def _call_once(piece: str) -> str:
        nonlocal calls
        calls += 1
        body = {"input_tibetan": piece, "target_language": "english"}
        resp = http_json(
            DM_CAT_TRANSLATE_URL,
            body,
            cache_dir=cache_dir,
            auth_token=auth_token,
            timeout=timeout,
            tries=tries,
        )
        return _extract_translation_field(resp)

    if len(src) <= max_single_chars:
        try:
            tr = _call_once(src)
            if tr:
                return tr, {
                    "model": "dharmamitra:cat-translate",
                    "status": "ok",
                    "calls": calls,
                    "calls_by_model": {"dharmamitra:cat-translate": calls},
                    "split_fallback": False,
                    "seconds": round(time.time() - t0, 3),
                }
        except DmError as exc:
            if not allow_shad_split_fallback:
                return "", {
                    "model": "dharmamitra:cat-translate",
                    "status": "error",
                    "error": str(exc),
                    "calls": calls,
                    "calls_by_model": {"dharmamitra:cat-translate": calls},
                    "split_fallback": False,
                    "seconds": round(time.time() - t0, 3),
                }

    # Shad-split fallback for oversized chunks or failed full-chunk requests
    pieces = split_tibetan_for_dm(src, max_chars=380)
    if len(pieces) <= 1 and len(src) <= max_single_chars:
        return "", {
            "model": "dharmamitra:cat-translate",
            "status": "error",
            "error": "Dharmamitra returned empty or failed without splittable sub-chunks.",
            "calls": calls,
            "calls_by_model": {"dharmamitra:cat-translate": calls},
            "split_fallback": False,
            "seconds": round(time.time() - t0, 3),
        }

    translated_parts: list[str] = []
    errors: list[str] = []
    for piece in pieces:
        try:
            part_tr = _call_once(piece)
            if part_tr:
                translated_parts.append(part_tr)
            else:
                errors.append("empty_part")
        except DmError as exc:
            errors.append(str(exc))

    if translated_parts and len(translated_parts) == len(pieces):
        return " ".join(translated_parts).strip(), {
            "model": "dharmamitra:cat-translate",
            "status": "ok_shad_split",
            "calls": calls,
            "calls_by_model": {"dharmamitra:cat-translate": calls},
            "split_fallback": True,
            "n_pieces": len(pieces),
            "seconds": round(time.time() - t0, 3),
        }

    return "", {
        "model": "dharmamitra:cat-translate",
        "status": "error",
        "error": "; ".join(errors) or "shad_split_incomplete",
        "calls": calls,
        "calls_by_model": {"dharmamitra:cat-translate": calls},
        "split_fallback": True,
        "n_pieces": len(pieces),
        "seconds": round(time.time() - t0, 3),
    }


def search_quotations(
    quoted_tibetan: str,
    *,
    max_depth: int = 30,
    cache_dir: Path | str | None = DEFAULT_DM_CACHE,
    auth_token: str | None = None,
    timeout: int = 90,
    tries: int = 3,
) -> dict[str, Any]:
    """Dharmamitra Tibetan primary quotation search (v4.2 §3.3).

    Returns `{"status": "ok"|"error", "results": [...], "query": ...}`.
    """
    q = (quoted_tibetan or "").strip()
    if not q:
        return {"status": "empty_query", "results": [], "query": q}

    body = {
        "search_input": q,
        "input_encoding": "tibetan",
        "search_type": "regular",
        "filter_source_language": "bo",
        "filter_target_language": "all",
        "do_ranking": False,
        "max_depth": max_depth,
    }
    try:
        resp = http_json(
            DM_PRIMARY_SEARCH_URL,
            body,
            cache_dir=cache_dir,
            auth_token=auth_token,
            timeout=timeout,
            tries=tries,
        )
        results = resp.get("results", []) if isinstance(resp, dict) else (resp if isinstance(resp, list) else [])
        return {"status": "ok", "results": results, "query": q}
    except DmError as exc:
        return {"status": "error", "error": str(exc), "results": [], "query": q}
