"""Text completion behind a judge spec string ``<backend>:<model>``, with an on-disk cache.

  agy:<model>         Antigravity CLI (``agy -p``) on the user's Google login. Gemini without an API key.
                      It has no zero-reasoning tier, so use the ``-low`` model, e.g. agy:gemini-3.8-flash-low.
  gemini:<model>      Gemini generateContent API (needs GEMINI_API_KEY, auto-loaded from .env if unset).
                      Bare models send thinkingBudget=0 (override with MEVAL_GEMINI_THINKING); appending
                      ``@low``, ``@medium``, ``@high``, or ``@minimal`` sends ``thinkingLevel`` instead
                      (e.g. ``gemini:gemini-4-argon@medium``).
  claude-cli:<model>  headless Claude Code (``claude -p``) on the user's login, tools off, ``--effort low``.
  anthropic:<model>   Messages API (needs ANTHROPIC_API_KEY).
  openai:<model>      OpenAI Chat Completions API (needs OPENAI_API_KEY). Supports ``@none|@low|@medium|@high``
                      reasoning_effort suffix (e.g. ``openai:gpt-5.4`` or ``openai:gpt-5.4@low``).

Adapted from chinese-workflow's ``llm/backends.py`` (same author), trimmed to what the judge needs.
Every call is cached by (spec, system, user, sample), so re-running a judgment costs nothing.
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

CACHE = Path(os.environ.get("MEVAL_CACHE", Path.home() / ".cache" / "mitra-eval"))
LIMITS = {"agy": int(os.environ.get("MEVAL_AGY_JOBS", "4")), "claude-cli": int(os.environ.get("MEVAL_CLAUDE_JOBS", "6")),
          "gemini": 16, "anthropic": 8, "openai": int(os.environ.get("MEVAL_OPENAI_JOBS", "8"))}
_SEMS = {k: threading.BoundedSemaphore(v) for k, v in LIMITS.items()}
_SCRATCH = Path(tempfile.gettempdir()) / "mitra-eval-empty"
_DOTENV_CACHE: dict[str, str] | None = None


def _dotenv_candidates() -> tuple[Path, ...]:
    here = Path(__file__).resolve()
    cands = [Path.cwd() / ".env"]
    for depth in (2, 3, 4):
        if len(here.parents) > depth:
            cands.append(here.parents[depth] / ".env")
    return tuple(dict.fromkeys(cands))


def _load_dotenv() -> dict[str, str]:
    global _DOTENV_CACHE
    if _DOTENV_CACHE is not None:
        return _DOTENV_CACHE
    vals: dict[str, str] = {}
    for p in _dotenv_candidates():
        if not p.is_file():
            continue
        try:
            for raw in p.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                if line.startswith("export "):
                    line = line[7:].strip()
                k, _, v = line.partition("=")
                k = k.strip()
                v = v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                    v = v[1:-1]
                if k and k not in vals:
                    vals[k] = v
        except OSError:
            continue
    _DOTENV_CACHE = vals
    return vals


def _get_env(name: str, *fallbacks: str) -> str:
    for k in (name, *fallbacks):
        v = os.environ.get(k)
        if v:
            return v
    if os.environ.get("MEVAL_NO_DOTENV"):
        return ""
    dotenv = _load_dotenv()
    for k in (name, *fallbacks):
        if dotenv.get(k):
            return dotenv[k]
    return ""


class BackendError(RuntimeError):
    pass


@dataclass
class Completion:
    text: str
    spec: str = ""
    seconds: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    cached: bool = False
    meta: dict = field(default_factory=dict)


def cache_key(spec: str, system: str, user: str, sample: int) -> str:
    blob = json.dumps([spec, system, user, sample], ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def is_cached(spec: str, system: str, user: str, sample: int = 0, cache_dir: Path | None = CACHE) -> bool:
    """Whether `complete` would answer this call from disk; lets a caller budget only the calls that cost quota."""
    if cache_dir is None:
        return False
    key = cache_key(spec, system, user, sample)
    return (Path(cache_dir) / key[:2] / f"{key}.json").exists()


def complete(spec: str, system: str, user: str, *, sample: int = 0, cache_dir: Path | None = CACHE,
             timeout: int = 300, retries: int = 3) -> Completion:
    backend, _, model = spec.partition(":")
    if backend not in _SEMS or not model:
        raise BackendError(f"bad judge spec {spec!r}; expected one of {sorted(_SEMS)} as '<backend>:<model>'")
    key = cache_key(spec, system, user, sample)
    path = Path(cache_dir) / key[:2] / f"{key}.json" if cache_dir is not None else None
    if path is not None and path.exists():
        d = json.loads(path.read_text(encoding="utf-8"))
        d["cached"] = True
        return Completion(**d)
    fn = {"agy": _agy, "gemini": _gemini, "claude-cli": _claude_cli, "anthropic": _anthropic,
          "openai": _openai}[backend]
    err: Exception | None = None
    for attempt in range(retries):
        try:
            with _SEMS[backend]:
                t0 = time.time()
                c = fn(model, system, user, timeout=timeout)
                c.seconds = round(time.time() - t0, 2)
            if not c.text.strip():
                raise BackendError("empty reply")
            c.spec = spec
            if path is not None:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(f".tmp{threading.get_ident()}")
                tmp.write_text(json.dumps(asdict(c), ensure_ascii=False), encoding="utf-8")
                tmp.replace(path)
            return c
        except (BackendError, subprocess.TimeoutExpired, urllib.error.URLError, json.JSONDecodeError, KeyError,
                IndexError, ValueError) as e:
            err = e
            if attempt + 1 < retries:
                time.sleep(min(30, 3 * 2 ** attempt))
    raise BackendError(f"{spec}: {err}")


def _run(argv: list[str], stdin: str | None, timeout: int) -> str:
    _SCRATCH.mkdir(parents=True, exist_ok=True)
    p = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout, cwd=_SCRATCH)
    if p.returncode != 0:
        raise BackendError(f"exit {p.returncode}: {(p.stderr or p.stdout)[-400:]}")
    return p.stdout


def _agy(model, system, user, *, timeout):
    prompt = ("SYSTEM INSTRUCTIONS (follow exactly; do not use any tools, do not read or write files):\n"
              f"{system}\n\n---\n\n{user}")
    out = _run([os.environ.get("MEVAL_AGY_BIN", "agy"), "-p", prompt, "--model", model, "--output-format", "json",
                "--print-timeout", f"{timeout}s", "--sandbox", "--disable-slash-commands"], None, timeout + 30)
    d = json.loads(out[out.index("{"):])
    if d.get("status") != "SUCCESS":
        raise BackendError(f"agy status {d.get('status')}: {str(d)[:300]}")
    u = d.get("usage", {})
    return Completion(text=d.get("response") or "", input_tokens=u.get("input_tokens", 0),
                      output_tokens=u.get("output_tokens", 0) + u.get("thinking_tokens", 0))


def _claude_cli(model, system, user, *, timeout):
    argv = [os.environ.get("MEVAL_CLAUDE_BIN", "claude"), "-p", "--model", model, "--system-prompt", system,
            "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
            "--no-session-persistence", "--output-format", "json",
            "--effort", os.environ.get("MEVAL_CLAUDE_EFFORT", "low")]
    d = json.loads(_run(argv, user, timeout))
    if d.get("is_error"):
        raise BackendError(f"claude error: {str(d.get('result'))[:300]}")
    u = d.get("usage", {})
    return Completion(text=d.get("result") or "", input_tokens=u.get("input_tokens", 0)
                      + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0),
                      output_tokens=u.get("output_tokens", 0), cost_usd=d.get("total_cost_usd", 0.0))


def _post(url, body, headers, timeout):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"content-type": "application/json", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise BackendError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}") from e


def _gemini(model, system, user, *, timeout):
    key = _get_env("GEMINI_API_KEY", "GOOGLE_API_KEY")
    if not key:
        raise BackendError("GEMINI_API_KEY not set")
    model_id, _, level = model.partition("@")
    if level:
        gen = {"maxOutputTokens": 8192, "thinkingConfig": {"thinkingLevel": level.upper()}}
    else:
        gen = {"temperature": 0, "maxOutputTokens": 4096,
               "thinkingConfig": {"thinkingBudget": int(os.environ.get("MEVAL_GEMINI_THINKING", "0"))}}
    d = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent",
              {"systemInstruction": {"parts": [{"text": system}]},
               "contents": [{"role": "user", "parts": [{"text": user}]}], "generationConfig": gen},
              {"x-goog-api-key": key}, timeout)
    parts = d["candidates"][0]["content"]["parts"]
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    u = d.get("usageMetadata", {})
    thoughts = u.get("thoughtsTokenCount", 0)
    return Completion(text=text, input_tokens=u.get("promptTokenCount", 0),
                      output_tokens=u.get("candidatesTokenCount", 0) + thoughts,
                      meta={"thoughts_tokens": thoughts} if thoughts else {})


def _anthropic(model, system, user, *, timeout):
    key = _get_env("ANTHROPIC_API_KEY")
    if not key:
        raise BackendError("ANTHROPIC_API_KEY not set")
    base = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com").rstrip("/")
    d = _post(f"{base}/v1/messages", {"model": model, "max_tokens": 4096, "temperature": 0, "system": system,
                                      "messages": [{"role": "user", "content": user}]},
              {"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout)
    u = d.get("usage", {})
    return Completion(text="".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text"),
                      input_tokens=u.get("input_tokens", 0), output_tokens=u.get("output_tokens", 0))


def _openai(model, system, user, *, timeout):
    key = _get_env("OPENAI_API_KEY")
    if not key:
        raise BackendError("OPENAI_API_KEY not set")
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model_id, _, level = model.partition("@")
    effort = (level or os.environ.get("MEVAL_OPENAI_REASONING", "")).strip().lower()
    is_reasoning_family = model_id.startswith(("gpt-5", "o1", "o3", "o4"))
    body: dict = {
        "model": model_id,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "max_completion_tokens": 8192 if (effort and effort != "none") else 4096,
    }
    if effort:
        body["reasoning_effort"] = effort
    if not is_reasoning_family or effort == "none":
        body["temperature"] = 0
    d = _post(f"{base}/chat/completions", body, {"Authorization": f"Bearer {key}"}, timeout)
    msg = d["choices"][0]["message"]
    content = msg.get("content") or ""
    if isinstance(content, list):
        content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
    u = d.get("usage", {})
    reasoning_tok = (u.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
    return Completion(text=content, input_tokens=u.get("prompt_tokens", 0),
                      output_tokens=u.get("completion_tokens", 0),
                      meta={"reasoning_tokens": reasoning_tok} if reasoning_tok else {})
