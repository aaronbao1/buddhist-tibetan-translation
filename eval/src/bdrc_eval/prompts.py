"""Gregory Forgues's BDRC judge prompt (benchmark v1), copied unchanged.

Source: github.com/GregoryForgues/benchmark_Tib_Eng_v.1 @ 84f3575fe0c006662f2ce5455d814375d8cbd722,
scripts/benchmark_scale_openrouter_judge_runner.py: SYSTEM_PROMPT L49-52, PROMPT_TEMPLATE L53-93,
render_prompt L1173-1188. That repository declares no licence: keep this file private, or ask Forgues, before
publishing it. The two strings are pinned by sha256 (checked at import and in the tests), so an accidental edit
fails loudly.

The only edits ever applied are the language substitutions in `system()` and `template()`, which are the
identity for Tibetan. For any other language they are a declared divergence (docs/research/forgues.md §10).
"""

from __future__ import annotations

import hashlib
import json

PROMPT_TEMPLATE_ID = "lotsawa_benchmark_gemini_mqm_judge.v1"
SYSTEM_PROMPT = 'You are a deterministic Classical Tibetan to English translation quality judge. Return only valid JSON matching the requested schema.'
PROMPT_TEMPLATE = """Judge this candidate English translation of a Classical Tibetan Buddhist source passage.

Use an MQM-style rubric adapted for Buddhist translation:
- score_overall: 0 to 100, where 100 is publication-ready and 0 is unusable.
- semantic_adequacy_score: fidelity to the Tibetan source meaning.
- terminology_score: Buddhist technical terminology accuracy and consistency.
- doctrinal_precision_score: preservation of doctrinal/philosophical distinctions.
- style_register_score: fluent, restrained English suitable for scholarly Buddhist translation.

Flag critical_failure only for severe mistranslation, hallucination, unreadable output, or pervasive omission/addition.
Flag omission_flag for materially missing source content.
Flag addition_flag for materially unsupported added content.

Return exactly one JSON object with these keys:
{
  "score_overall": number,
  "semantic_adequacy_score": number,
  "terminology_score": number,
  "doctrinal_precision_score": number,
  "style_register_score": number,
  "critical_failure": boolean,
  "omission_flag": boolean,
  "addition_flag": boolean,
  "error_tags": [string],
  "mqm_errors": [
    {
      "category": "accuracy|terminology|doctrinal_precision|omission|addition|untranslated|fluency|style|locale|consistency|formatting",
      "severity": "minor|major|critical",
      "span": string,
      "description": string,
      "rationale_code": string
    }
  ],
  "rationale": string,
  "rationale_code": string
}

Allowed rationale_code values: NO_MATERIAL_ERRORS, PROVIDER_REPORTED_MQM_FINDING, CRITICAL_FAILURE, INSUFFICIENT_EVIDENCE_ABSTAIN.
If there are no material errors, use error_tags=[] and mqm_errors=[].
Do not include markdown, prose outside JSON, or additional keys.
"""

SHA256 = {"SYSTEM_PROMPT": "cb6df92fe52ad53207b05d09efede7d2d6b493b5575376e7f3e0cba237110dfd",
          "PROMPT_TEMPLATE": "3c06cd0541b025b9049ef875ce1998f4f62989ab3bc5f1d5365fd359591084d9"}
for _name, _text in (("SYSTEM_PROMPT", SYSTEM_PROMPT), ("PROMPT_TEMPLATE", PROMPT_TEMPLATE)):
    if hashlib.sha256(_text.encode("utf-8")).hexdigest() != SHA256[_name]:
        raise ImportError(f"bdrc_eval.prompts.{_name} no longer matches Forgues's text (sha256 mismatch)")

# (long name, short name). Tibetan is his wording, so the substitutions below change nothing for "bo".
LANG = {"bo": ("Classical Tibetan", "Tibetan"), "zh": ("Classical Chinese", "Chinese"),
        "sa": ("Sanskrit", "Sanskrit"), "pi": ("Pali", "Pali")}
DEFAULT_SCOPE = "mitra-eval"


def _lang(code: str) -> tuple[str, str]:
    if code not in LANG:
        raise ValueError(f"unsupported language {code!r}; have {sorted(LANG)}")
    return LANG[code]


def system(lang: str) -> str:
    return SYSTEM_PROMPT.replace("Classical Tibetan", _lang(lang)[0])


def template(lang: str) -> str:
    long, short = _lang(lang)
    return (PROMPT_TEMPLATE.replace("Classical Tibetan Buddhist", f"{long} Buddhist")
            .replace("the Tibetan source meaning", f"the {short} source meaning"))


def render(item: dict, system_id: str, hyp: str, *, blind: bool = False, scope: str = DEFAULT_SCOPE) -> str:
    """His render_prompt: five blocks joined by blank lines. The judge sees the source and one candidate, with
    no reference and no context. He includes the system id in the metadata block, so his judge is not blind;
    blind=True drops that block (a declared divergence; his own blinding test moved scores by under 1 point)."""
    if not (item.get("src") or "").strip():
        raise ValueError(f"item {item.get('id')!r} has no source text")
    parts = [template(item["lang"]).strip()]
    if not blind:
        metadata = {"candidate_id": f"{system_id}::{item['id']}", "system_id": system_id, "passage_id": item["id"],
                    "benchmark_scope_id": scope}
        parts.append("Candidate metadata:\n" + json.dumps(metadata, ensure_ascii=False, sort_keys=True))
    parts += ["Source text:\n" + item["src"], "Candidate translation:\n" + (hyp or ""), "Return JSON only."]
    return "\n\n".join(parts)


def prompt_hash(user: str) -> str:
    return hashlib.sha256(user.encode("utf-8")).hexdigest()
