"""One BDRC judge call -> one validated row. Validation follows Forgues's runner and fails closed:
a missing key, an extra key, an out-of-range score, a non-boolean flag, a bad enum, or an empty rationale all
reject the reply. Scores are never clamped. (His code: parse_judge_content L1201-1211, normalize_mqm_errors
L1214-1243, normalize_judge_payload L1246-1308, numeric_field L585-591, list_of_strings L598-611.)

The completion function is injectable so tests need no model.
"""

from __future__ import annotations

import json
import re
from typing import Callable

from bdrc_eval import prompts
from mitra_eval.backends import complete as _complete

SCORES = ("score_overall", "semantic_adequacy_score", "terminology_score", "doctrinal_precision_score",
          "style_register_score")
FLAGS = ("critical_failure", "omission_flag", "addition_flag")
REQUIRED = set(SCORES) | set(FLAGS) | {"error_tags", "mqm_errors", "rationale", "rationale_code"}
ALLOWED_EXTRA = {"critical_failure_reason"}
MQM_CATEGORIES = {"accuracy", "terminology", "doctrinal_precision", "omission", "addition", "untranslated",
                  "fluency", "style", "locale", "consistency", "formatting"}
SEVERITIES = {"minor", "major", "critical"}
RATIONALE_CODES = {"NO_MATERIAL_ERRORS", "PROVIDER_REPORTED_MQM_FINDING", "CRITICAL_FAILURE",
                   "INSUFFICIENT_EVIDENCE_ABSTAIN"}
PARSE_MODES = ("extract_single_object", "strict")
ATTEMPTS = 3  # his judge_one_candidate: one call plus two retries, same prompt each time

Complete = Callable[..., object]


class JudgeValidationError(ValueError):
    pass


def parse(content: str, *, mode: str = "extract_single_object") -> dict:
    """strict: the reply must be a JSON object and nothing else. extract_single_object: one surrounding
    code fence is also accepted. Both are his modes; neither tolerates prose around the object."""
    if mode not in PARSE_MODES:
        raise JudgeValidationError(f"unsupported_json_parse_mode:{mode}")
    text = content or ""
    if mode == "extract_single_object":
        text = text.strip()
        m = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.IGNORECASE | re.DOTALL)
        if m:
            text = m.group(1).strip()
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as e:
        raise JudgeValidationError(f"judge_json_parse_error:{e.msg}") from e
    if not isinstance(payload, dict):
        raise JudgeValidationError("judge_json_not_object")
    return payload


def _text(d: dict, key: str) -> str:
    v = d.get(key)
    return v.strip() if isinstance(v, str) else ""


def _mqm_errors(value) -> list[dict]:
    if not isinstance(value, list):
        raise JudgeValidationError("mqm_errors_not_list")
    out = []
    for i, e in enumerate(value, start=1):
        if not isinstance(e, dict):
            raise JudgeValidationError(f"mqm_error_{i}_not_object")
        row = {k: _text(e, k) for k in ("category", "severity", "span", "description", "rationale_code")}
        if row["category"] not in MQM_CATEGORIES:
            raise JudgeValidationError(f"mqm_error_{i}_invalid_category:{row['category']}")
        if row["severity"] not in SEVERITIES:
            raise JudgeValidationError(f"mqm_error_{i}_invalid_severity:{row['severity']}")
        if not row["description"]:
            raise JudgeValidationError(f"mqm_error_{i}_missing_description")
        if row["rationale_code"] not in RATIONALE_CODES:
            raise JudgeValidationError(f"mqm_error_{i}_invalid_rationale_code:{row['rationale_code']}")
        out.append(row)
    return out


def normalize(payload: dict) -> dict:
    missing = sorted(REQUIRED - set(payload))
    if missing:
        raise JudgeValidationError(f"judge_payload_missing:{','.join(missing)}")
    extra = sorted(set(payload) - REQUIRED - ALLOWED_EXTRA)
    if extra:
        raise JudgeValidationError(f"judge_payload_extra_keys:{','.join(extra)}")
    out: dict = {}
    for k in SCORES:
        v = payload[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0.0 <= float(v) <= 100.0:
            raise JudgeValidationError(f"invalid_score:{k}")
        out[k] = float(v)
    for k in FLAGS:
        if not isinstance(payload[k], bool):
            raise JudgeValidationError(f"invalid_bool:{k}")
        out[k] = payload[k]
    tags = payload["error_tags"]
    if not isinstance(tags, list) or any(not isinstance(t, str) or not t.strip() for t in tags):
        raise JudgeValidationError("error_tags_not_string_list")
    out["error_tags"] = list(dict.fromkeys(t.strip() for t in tags))
    out["mqm_errors"] = _mqm_errors(payload["mqm_errors"])
    out["rationale"] = _text(payload, "rationale")
    if not out["rationale"]:
        raise JudgeValidationError("missing_rationale")
    out["rationale_code"] = _text(payload, "rationale_code")
    if out["rationale_code"] not in RATIONALE_CODES:
        raise JudgeValidationError(f"invalid_rationale_code:{out['rationale_code']}")
    return out


def judge_one(item: dict, system_id: str, hyp: str, spec: str, *, blind: bool = False,
              parse_mode: str = "extract_single_object", attempts: int = ATTEMPTS,
              complete: Complete = _complete) -> dict:
    """Judge one candidate. Raises JudgeValidationError after `attempts` invalid replies; the caller records a
    missing row, never a zero."""
    user = prompts.render(item, system_id, hyp, blind=blind)
    last: Exception | None = None
    for attempt in range(attempts):
        # `sample` only varies the cache key, so a cached invalid reply is not replayed on the retry.
        c = complete(spec, prompts.system(item["lang"]), user, sample=1000 * attempt)
        try:
            row = normalize(parse(getattr(c, "text", ""), mode=parse_mode))
        except JudgeValidationError as e:
            last = e
            continue
        return {**row, "prompt_hash": prompts.prompt_hash(user), "retry_count": attempt,
                "cached": bool(getattr(c, "cached", False))}
    raise JudgeValidationError(f"{spec}: no valid judgment after {attempts} attempts: {last}")
