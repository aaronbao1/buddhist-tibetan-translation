"""Model-agnostic cached text completion client for Classical Tibetan translation workflows.

Supports:
  claude-cli:<model>                   Headless Claude Code CLI (`claude -p`), tool-free, isolated scratch cwd.
  gemini:<model>[@low|@medium|@high]   Gemini REST generateContent API with `thinkingLevel` & thought-part filter.
  openai:<model>[@low|@medium|@high]   OpenAI Chat Completions REST API (e.g., `openai:gpt-5.4`).
  anthropic:<model>                    Anthropic Messages REST API (`ANTHROPIC_API_KEY`).
  echo:<anything>                      Deterministic offline test double.

NOTE: `agy:` is explicitly disabled because nested `agy -p` calls hang inside active swarms.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_CACHE = Path(os.environ.get("TW_LLM_CACHE", Path.home() / ".cache" / "tibetan-workflow" / "llm"))

_LIMITS: dict[str, int] = {
    "claude-cli": int(os.environ.get("TW_CLAUDE_JOBS", os.environ.get("CW_CLAUDE_JOBS", "6"))),
    "gemini": int(os.environ.get("TW_GEMINI_JOBS", "8")),
    "openai": int(os.environ.get("TW_OPENAI_JOBS", "8")),
    "anthropic": int(os.environ.get("TW_ANTHROPIC_JOBS", "8")),
    "echo": 64,
}
_SEMS = {k: threading.BoundedSemaphore(v) for k, v in _LIMITS.items()}
_SCRATCH = Path(tempfile.gettempdir()) / "tw-llm-empty"
_DOTENV_LOADED = False
_DOTENV_LOCK = threading.Lock()

# Pricing per 1M tokens (aligned with E23/E24 cost accounting).
PRICING_USD_PER_1M: dict[str, dict[str, float]] = {
    "gemini:gemini-4-argon@high": {"in_nov": 2.0, "out_nov": 10.0, "in_dec": 4.0, "out_dec": 20.0},
    "gemini:gemini-4-argon@medium": {"in_nov": 2.0, "out_nov": 10.0, "in_dec": 4.0, "out_dec": 20.0},
    "gemini:gemini-4-argon@low": {"in_nov": 2.0, "out_nov": 10.0, "in_dec": 4.0, "out_dec": 20.0},
    "gemini:gemini-4-argon": {"in_nov": 2.0, "out_nov": 10.0, "in_dec": 4.0, "out_dec": 20.0},
    "gemini:gemini-4-carbon@medium": {"in_nov": 0.5, "out_nov": 2.5, "in_dec": 1.0, "out_dec": 5.0},
    "gemini:gemini-4-carbon": {"in_nov": 0.5, "out_nov": 2.5, "in_dec": 1.0, "out_dec": 5.0},
    "gemini:gemini-3.8-flash@high": {"in_nov": 0.75, "out_nov": 3.75, "in_dec": 1.5, "out_dec": 7.5},
    "gemini:gemini-3.8-flash@low": {"in_nov": 0.75, "out_nov": 3.75, "in_dec": 1.5, "out_dec": 7.5},
    "gemini:gemini-3.8-flash": {"in_nov": 0.75, "out_nov": 3.75, "in_dec": 1.5, "out_dec": 7.5},
    "openai:gpt-5.4": {"in_nov": 2.5, "out_nov": 15.0, "in_dec": 2.5, "out_dec": 15.0},
    "claude-cli:claude-opus-5-5": {"in_nov": 0.0, "out_nov": 0.0, "in_dec": 0.0, "out_dec": 0.0},
    "claude-cli:sonnet": {"in_nov": 0.0, "out_nov": 0.0, "in_dec": 0.0, "out_dec": 0.0},
    "claude-cli:haiku": {"in_nov": 0.0, "out_nov": 0.0, "in_dec": 0.0, "out_dec": 0.0},
}


class BackendError(RuntimeError):
    """Raised when an LLM backend fails or is misconfigured."""


@dataclass
class Completion:
    text: str
    spec: str
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    cached: bool = False
    meta: dict[str, Any] = field(default_factory=dict)


def _candidate_dotenv_paths() -> list[Path]:
    here = Path(__file__).resolve()
    paths: list[Path] = []
    # Walk up looking for .env (covers buddhist-tibetan-translation/.env and dharmamitra/.env)
    for parent in here.parents:
        cand = parent / ".env"
        if cand.exists() and cand not in paths:
            paths.append(cand)
        if parent.name == "dharmamitra":
            break
    cwd_env = Path.cwd() / ".env"
    if cwd_env.exists() and cwd_env not in paths:
        paths.append(cwd_env)
    return paths


def load_dotenv(paths: list[Path] | None = None, *, force: bool = False) -> list[str]:
    """Load key=value pairs from `.env` files into `os.environ` without overwriting existing vars."""
    global _DOTENV_LOADED
    with _DOTENV_LOCK:
        if _DOTENV_LOADED and not force and paths is None:
            return []
        loaded_keys: list[str] = []
        for candidate in (paths if paths is not None else _candidate_dotenv_paths()):
            if not candidate.exists():
                continue
            for raw_line in candidate.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                if line.startswith("export "):
                    line = line[len("export ") :].strip()
                key, _, val = line.partition("=")
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = val
                    loaded_keys.append(key)
        if paths is None:
            _DOTENV_LOADED = True
        return loaded_keys


def compute_cost_usd(tokens_by_model: dict[str, dict[str, int]]) -> tuple[float, float]:
    """Compute `(cost_usd_nov2026, cost_usd_dec2026)` from a `tokens_by_model` usage dict."""
    nov = 0.0
    dec = 0.0
    for spec, u in (tokens_by_model or {}).items():
        if not isinstance(u, dict):
            continue
        rate = PRICING_USD_PER_1M.get(spec) or PRICING_USD_PER_1M.get(spec.split("@")[0]) or {}
        in_t = int(u.get("input", u.get("input_tokens", 0)) or 0)
        out_t = int(u.get("output", u.get("output_tokens", 0)) or 0)
        nov += (in_t / 1_000_000) * rate.get("in_nov", 0.0) + (out_t / 1_000_000) * rate.get("out_nov", 0.0)
        dec += (in_t / 1_000_000) * rate.get("in_dec", 0.0) + (out_t / 1_000_000) * rate.get("out_dec", 0.0)
    return round(nov, 6), round(dec, 6)


def _key(spec: str, system: str, user: str, sample: int, extra: dict[str, Any]) -> str:
    blob = json.dumps(
        {"spec": spec, "system": system, "user": user, "sample": sample, "extra": extra},
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _cache_path(cache_dir: Path, key: str) -> Path:
    return cache_dir / key[:2] / f"{key}.json"


def complete(
    spec: str,
    system: str,
    user: str,
    *,
    sample: int = 0,
    cache_dir: Path | str | None = DEFAULT_CACHE,
    timeout: int = 360,
    retries: int = 3,
    effort: str | None = None,
    max_tokens: int = 8192,
    tag: str = "",
) -> Completion:
    """Execute a cached LLM completion. Raises `BackendError` after `retries` failures."""
    load_dotenv()
    backend, sep, model = spec.partition(":")
    if not sep:
        raise BackendError(f"Malformed model spec {spec!r}; expected '<backend>:<model>'.")
    if backend == "agy":
        raise BackendError(
            f"Backend 'agy:' ({spec!r}) is disabled because nested agy CLI calls hang inside swarms. "
            "Use 'gemini:<model>@low|@medium|@high' via REST API instead."
        )
    if backend not in _SEMS:
        raise BackendError(f"Unknown backend {backend!r} in spec {spec!r}.")

    extra: dict[str, Any] = {}
    if effort:
        extra["effort"] = effort
    if max_tokens != 8192:
        extra["max_tokens"] = max_tokens

    key = _key(spec, system, user, sample, extra)
    if cache_dir is not None:
        p = _cache_path(Path(cache_dir), key)
        if p.exists():
            d = json.loads(p.read_text(encoding="utf-8"))
            d["cached"] = True
            return Completion(**d)

    dispatch = {
        "claude-cli": _claude_cli,
        "gemini": _gemini,
        "openai": _openai,
        "anthropic": _anthropic,
        "echo": _echo,
    }
    fn = dispatch[backend]
    err: Exception | None = None
    for attempt in range(max(1, retries)):
        try:
            with _SEMS[backend]:
                t0 = time.time()
                c = fn(model, system, user, timeout=timeout, effort=effort, max_tokens=max_tokens)
                c.seconds = round(time.time() - t0, 3)
            c.spec = spec
            c.meta.update({"tag": tag, "sample": sample, "attempt": attempt, "effort": effort})
            if not c.text.strip():
                raise BackendError("empty reply")
            if cache_dir is not None:
                p = _cache_path(Path(cache_dir), key)
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = p.with_suffix(f".tmp.{os.getpid()}.{threading.get_ident()}")
                tmp.write_text(json.dumps(asdict(c), ensure_ascii=False), encoding="utf-8")
                tmp.replace(p)
            return c
        except (
            BackendError,
            subprocess.TimeoutExpired,
            urllib.error.URLError,
            urllib.error.HTTPError,
            json.JSONDecodeError,
            KeyError,
            OSError,
        ) as exc:
            err = exc
            if attempt + 1 < retries:
                time.sleep(min(60.0, 3.0 * (2**attempt)))
    raise BackendError(f"{spec}: {err}")


# ----------------------------------------------------------------------------------------------- backends


def _run_subprocess(argv: list[str], stdin: str | None, timeout: int) -> str:
    _SCRATCH.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout, cwd=_SCRATCH)
    if proc.returncode != 0:
        raise BackendError(f"exit {proc.returncode}: {(proc.stderr or proc.stdout)[-500:]}")
    return proc.stdout


def _post_json(url: str, body: dict[str, Any], headers: dict[str, str], timeout: int) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"content-type": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", errors="replace")[:300]
        except Exception:  # noqa: BLE001
            pass
        raise BackendError(f"HTTP {e.code} from {url}: {detail}") from e


def _claude_cli(model: str, system: str, user: str, *, timeout: int, effort: str | None, max_tokens: int) -> Completion:
    argv = [
        os.environ.get("TW_CLAUDE_BIN", os.environ.get("CW_CLAUDE_BIN", "claude")),
        "-p",
        "--model",
        model,
        "--tools",
        "",
        "--strict-mcp-config",
        "--setting-sources",
        "",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--output-format",
        "json",
    ]
    if system:
        argv += ["--system-prompt", system]
    if effort:
        argv += ["--effort", effort]
    out = _run_subprocess(argv, user, timeout)
    d = json.loads(out)
    if d.get("is_error"):
        raise BackendError(f"claude error: {str(d.get('result'))[:300]}")
    u = d.get("usage") or {}
    in_tok = (
        int(u.get("input_tokens", 0) or 0)
        + int(u.get("cache_creation_input_tokens", 0) or 0)
        + int(u.get("cache_read_input_tokens", 0) or 0)
    )
    out_tok = int(u.get("output_tokens", 0) or 0)
    return Completion(
        text=str(d.get("result") or ""),
        spec="",
        input_tokens=in_tok,
        output_tokens=out_tok,
        cost_usd=float(d.get("total_cost_usd", 0.0) or 0.0),
        meta={"models": list((d.get("modelUsage") or {}).keys())},
    )


def _gemini(model: str, system: str, user: str, *, timeout: int, effort: str | None, max_tokens: int) -> Completion:
    """Gemini REST `generateContent` supporting `@low`, `@medium`, `@high` thinkingLevel and filtering thought parts."""
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    if not key:
        raise BackendError("GEMINI_API_KEY not set")
    base_model, _, level = model.partition("@")
    config: dict[str, Any] = {"maxOutputTokens": max_tokens}
    if level:
        config["thinkingConfig"] = {"thinkingLevel": level.upper()}
    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": config,
    }
    if system:
        payload["systemInstruction"] = {"parts": [{"text": system}]}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{base_model}:generateContent"
    d = _post_json(url, payload, {"x-goog-api-key": key}, timeout)
    candidates = d.get("candidates") or []
    if not candidates:
        raise BackendError(f"Gemini returned no candidates: {json.dumps(d)[:300]}")
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    # Match v4.2 Part 3.1: filter out thought parts so reasoning traces never pollute output text.
    text = "".join(str(p.get("text") or "") for p in parts if not p.get("thought"))
    u = d.get("usageMetadata") or {}
    thoughts = int(u.get("thoughtsTokenCount", 0) or 0)
    cand_tok = int(u.get("candidatesTokenCount", 0) or 0)
    return Completion(
        text=text,
        spec="",
        input_tokens=int(u.get("promptTokenCount", 0) or 0),
        output_tokens=cand_tok + thoughts,
        meta={"thoughts_tokens": thoughts},
    )


def _openai(model: str, system: str, user: str, *, timeout: int, effort: str | None, max_tokens: int) -> Completion:
    """OpenAI Chat Completions REST API (supports `openai:gpt-5.4` and optional `@low|@medium|@high`)."""
    key = os.environ.get("OPENAI_API_KEY") or ""
    if not key:
        raise BackendError("OPENAI_API_KEY not set")
    base_model, _, level = model.partition("@")
    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    messages: list[dict[str, str]] = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user})
    body: dict[str, Any] = {
        "model": base_model,
        "messages": messages,
        "max_completion_tokens": max_tokens,
    }
    eff = level or effort
    if eff:
        body["reasoning_effort"] = eff.lower()
    d = _post_json(f"{base_url}/chat/completions", body, {"Authorization": f"Bearer {key}"}, timeout)
    choices = d.get("choices") or []
    if not choices:
        raise BackendError(f"OpenAI returned no choices: {json.dumps(d)[:300]}")
    text = str(((choices[0].get("message") or {}).get("content")) or "")
    u = d.get("usage") or {}
    comp_details = u.get("completion_tokens_details") or {}
    reasoning_tok = int(comp_details.get("reasoning_tokens", 0) or 0)
    return Completion(
        text=text,
        spec="",
        input_tokens=int(u.get("prompt_tokens", 0) or 0),
        output_tokens=int(u.get("completion_tokens", 0) or 0),
        meta={"thoughts_tokens": reasoning_tok},
    )


def _anthropic(model: str, system: str, user: str, *, timeout: int, effort: str | None, max_tokens: int) -> Completion:
    key = os.environ.get("ANTHROPIC_API_KEY") or ""
    if not key:
        raise BackendError("ANTHROPIC_API_KEY not set")
    base = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
    body: dict[str, Any] = {
        "model": model,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": user}],
    }
    if system:
        body["system"] = system
    d = _post_json(
        f"{base}/v1/messages",
        body,
        {"x-api-key": key, "anthropic-version": "2023-06-01"},
        timeout,
    )
    text = "".join(str(b.get("text") or "") for b in (d.get("content") or []) if b.get("type") == "text")
    u = d.get("usage") or {}
    return Completion(
        text=text,
        spec="",
        input_tokens=int(u.get("input_tokens", 0) or 0),
        output_tokens=int(u.get("output_tokens", 0) or 0),
    )


def _echo(model: str, system: str, user: str, *, timeout: int, effort: str | None, max_tokens: int) -> Completion:
    lines = [ln for ln in user.strip().splitlines() if ln.strip()]
    return Completion(text=lines[-1] if lines else "", spec="", input_tokens=len(user) // 4, output_tokens=16)
