"""Arm C — Direct Application of the Chinese E23 Production System to Classical Tibetan.

Direct 1:1 structural port of `chinese_workflow.translate.e23_production`:
  1. `CN-Frontier-Direct` (`translate_chunk_frontier`, ~5.1 calls/chunk):
     - Bidirectional Tibetan context (`prev10` + `next5`) + `<work_metadata>` card.
     - Conditional sparse/archaic punctuation syntactic pre-parse (`C1` on Opus).
     - 3-way cross-family parallel drafts: `[Opus 5.5, Gemini 4 Argon@medium, Gemini 3.8 Flash@high]`.
     - Anti-bloat de-calqued anonymized guided fusion (`GUIDED_INTEGRATE_BO_V2_USER` on Opus).
     - Unconditional conservative Opus clause-by-clause source-audit (`REVISE_BO_V2_USER`)
       + zero-call deterministic safety guard (`word_ratio in [0.88, 1.08]`, no new `[...]`, no chatter).
  2. `CN-Budget-Direct` (`translate_chunk_budget`, ~3.3 calls/chunk, STRICTLY 0 OPUS CALLS):
     - Enforced up-front & post-execution by `assert_zero_opus_models` / `assert_zero_opus_usage`.
     - Non-Opus parallel drafts: `[Argon@medium, Flash@high]` (or `+ Carbon@medium` if `use_carbon=True`).
     - Conditional `C1` on Argon.
     - Guided fusion (`prompt_variant="v1"`) on Argon.
     - Targeted `argon_guard_repair` firing ONLY on lint flags, coverage collapse, anomalous length,
       or `draft_chrf < 45`, gated by `deterministic_argon_guard`.
"""

from __future__ import annotations

import concurrent.futures as cf
import hashlib
import re
import time
from pathlib import Path
from typing import Any

from tibetan_workflow.context.chunk_context import build_bidirectional_context
from tibetan_workflow.llm import backends as B
from tibetan_workflow.llm.jsonutil import extract_json
from tibetan_workflow.segment.tibetan_chunker import count_tibetan_syllables, split_tibetan_sentences
from tibetan_workflow.translate import core

# --------------------------------------------------------------------------------------------- constants

DEFAULT_FRONTIER_METHOD = "CN-Frontier-Direct"
DEFAULT_BUDGET_METHOD = "CN-Budget-Direct"

DEFAULT_PRODUCTION_MODELS: dict[str, str] = {
    "opus": "claude-cli:claude-opus-5-5",
    "argon": "gemini:gemini-4-argon@medium",
    "carbon": "gemini:gemini-4-carbon@medium",
    "flash": "gemini:gemini-3.8-flash@high",
}

BUDGET_MODEL_KEYS = ("argon", "carbon", "flash", "repair")
ARCHAIC_PUNCT_MODES = frozenset({"sparse_archaic", "unpunctuated_verse", "archaic_old_tibetan"})

_BRACKET_SPAN_RE = re.compile(r"\[[^\]]+\]")
_EN_SENT_SPLIT_RE = re.compile(r"[.!?;:\n]+")

_ESOTERIC_TIB_RE = re.compile(
    r"ཨོཾ|ཧཱུྃ|སྭཱ་ཧཱ|ཕཊ|ཏདྱ་?ཐཱ|ན་མོ་བྷ་ག་ཝ་ཏེ|སྔགས|གཟུངས|རིག་སྔགས|"
    r"[\u0F4A-\u0F4E\u0F65\u0F71\u0F73\u0F75\u0F83]{3,}"
)

# Deterministic linter regexes (Tibetan analogue of E23-C3)
_PALI_ONLY_RE = re.compile(
    r"\b(Gotama|Moggallāna|Sāriputta|pācittiya|dhamma|nibbāna|bhikkhu|sutta|kamma|saṅgha|kilesa|jhāna)\b"
)
_SKT_ONLY_RE = re.compile(
    r"\b(Gautama|Maudgalyāyana|Śāriputra|Nirvāṇa|nirvāṇa|bhikṣu|śrāmaṇera|sūtra|karma|prāyaścittika|kleśa|dhyāna|saṃgha)\b"
)
_DIACRITIC_WORD_RE = re.compile(r"\b\w*[āīūṛṝḷḹṃḥṅñṭḍṇśṣĀĪŪṚṜḶḸṂḤṄÑṬḌṆŚṢ]\w*\b")
_WYLIE_IN_EN_RE = re.compile(
    r"\b(?:sangs\s+rgyas|byang\s+chub|bcom\s+ldan|chos\s+kyi|rnam\s+par|stong\s+pa\s+nyid|tshad\s+ma)\b",
    re.I,
)
_MANTRA_ELLIPSIS_RE = re.compile(r"(?:\.\.\.|…)")
_TIB_CHAR_RE = re.compile(r"[\u0F00-\u0FFF]")

_ENUM_BO_RE = re.compile(
    r"(གསུམ|བཞི|ལྔ|དྲུག|བདུན|བརྒྱད|དགུ|བཅུ)་?(པོ|རྣམས|ཚུལ|རིམ|སྒོ|དོན|དབྱེ་བ)"
)
_NUM_WORDS_BO: dict[str, tuple[str, ...]] = {
    "གསུམ": ("three", "3", "third", "triple", "threefold"),
    "བཞི": ("four", "4", "fourth", "fourfold"),
    "ལྔ": ("five", "5", "fifth", "fivefold"),
    "དྲུག": ("six", "6", "sixth", "sixfold"),
    "བདུན": ("seven", "7", "seventh", "sevenfold"),
    "བརྒྱད": ("eight", "8", "eighth", "eightfold"),
    "དགུ": ("nine", "9", "ninth", "ninefold"),
    "བཅུ": ("ten", "10", "tenth", "tenfold"),
}

_CALQUE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("bodies_of_consciousness", re.compile(r"\bbodies of consciousness\b", re.I)),
    ("gone_to_thusness", re.compile(r"\bgone to thusness\b", re.I)),
    ("equal_and_immediate_condition", re.compile(r"\bequal and immediate condition\b", re.I)),
    ("awaken_to_or_know", re.compile(r"\bawaken(?:s|ed|ing)? to or know(?:s|ing)?\b", re.I)),
)

# --------------------------------------------------------------------------------------------- frozen Tibetan E23-v2 prompts

E23_BO_DRAFT_SYS = (
    "You are an expert translator of Classical Tibetan (Buddhist) texts into accurate, idiomatic "
    "scholarly English. Return only the English translation text."
)

E23_BO_DRAFT_USER = """The material in <context> is orientation only—do NOT translate <work_metadata>, <preceding_source>, or <following_source>. Use <preceding_source> and <following_source> to resolve coreference, ellipsis, speaker turns, and clause/quote boundaries. Translate ONLY <source> into accurate, idiomatic scholarly English matching the work's Buddhist tradition. Do not add commentary or mention being an AI. Return only the English translation text.

{context}

<source>
{src}
</source>"""

E23_BO_COMMENTARY_GUARDRAIL = (
    "Use <commentary_exegesis> ONLY to disambiguate the meaning, omitted subjects, doctrinal terms, "
    "syntax, and quotation boundaries of <source>. Translate ONLY <source> itself—NEVER insert "
    "commentarial explanations, scholastic subdivisions, or claims absent from <source>."
)

GUIDED_INTEGRATE_BO_SYS = "You are an expert translator of Classical Tibetan Buddhist texts into English."

GUIDED_INTEGRATE_BO_USER = """Below are a Classical Tibetan source chunk, its metadata/context, and {n} anonymized English draft translations in no particular order.

Compare the drafts clause by clause against <source> (using <work_metadata>, <preceding_source>, and <following_source> for orientation only—never translate them). Treat every draft as equally fallible. Check every clause for:
1. Technical & doctrinal precision: use standard scholarly Buddhist English appropriate to the tradition in <work_metadata> (e.g., distinguish བྱམས་པ loving-kindness vs སྙིང་རྗེ compassion, རྣམ་ཤེས consciousness vs ཡེ་ཤེས primordial/gnostic wisdom, ཆོས phenomenon/dharma, ཕུང་པོ aggregate, འདུ་བྱེད conditioning factor; if Punctuation is sparse_archaic or unpunctuated_verse, verify clause breaks from Tibetan grammar rather than trusting punctuation blindly).
2. Syntax & scope: verify ergative/instrumental agents (གིས/ཀྱིས/གྱིས/ས), case particles (ལ/ལས/ན), negation/double-negation scope (མི/མ/མེད/མིན; prasajya vs paryudāsa), connectives (སྟེ/ནས/ཀྱང/པས), and quotation/objector boundaries (ཞེས/ཅེས/ཞེ་ན).
3. Natural scholarly English (anti-calque): write fluent, idiomatic academic English—eliminate wooden Tibetan calques (e.g., render རྣམ་ཤེས་ཚོགས་དྲུག as "six classes of consciousness", not "six bodies of consciousness"; avoid mechanical participial chains and redundant synonym pairs). Do NOT add commentary or glosses, EXCEPT minimal contextually licensed words needed to prevent literal absurdity.
4. Names, mantras & script uniformity: use ONE consistent convention throughout the chunk (standard Sanskrit IAST with full diacritics for secure Indic terms/names/mantras; phonetic Tibetan for Tibetan names—never mix Sanskrit and Pāli forms like Nirvāṇa + Gotama, or dump untranslated raw Wylie alongside Sanskrit IAST in running English). Transliterate mantras and dhāraṇīs faithfully in IAST without abridgment or ellipses.
5. Boundaries, quotes, verse & completeness: preserve every clause, numeral, and repeated formula without omission or duplication; keep honorific distinctions (e.g., བཀའ་སྩལ vs སྨྲས) and render metrical verse line-by-line; ensure all quotation marks are balanced within the chunk.

Resolve every disagreement directly from the Tibetan (synthesizing a fresh accurate reading if no draft gets it right).{specialist_note} Return only the English translation text.

{context}

<source>
{src}
</source>{specialist_blocks}

{drafts}"""

GUIDED_INTEGRATE_BO_V2_USER = """Below are a Classical Tibetan source chunk, its metadata/context, and {n} anonymized English draft translations in no particular order.

Compare the drafts clause by clause against <source> (using <work_metadata>, <preceding_source>, and <following_source> for orientation only—never translate them). Treat every draft as equally fallible. Synthesize one tight, accurate, idiomatic scholarly English translation checking every clause for:
1. Technical & doctrinal precision: use standard scholarly Buddhist English appropriate to the tradition in <work_metadata> (e.g., distinguish བྱམས་པ loving-kindness vs སྙིང་རྗེ compassion, རྣམ་ཤེས consciousness vs ཡེ་ཤེས wisdom, ཆོས phenomenon/dharma, ཕུང་པོ aggregate, འདུ་བྱེད conditioning factor; if Punctuation is sparse_archaic or unpunctuated_verse, verify clause breaks directly from Tibetan grammar rather than trusting punctuation blindly).
2. Syntax, ergative & negation scope: verify ergative/case relations (གིས/ཀྱིས/གྱིས/ལ/ལས), negation/double-negation scope (མི/མ/མེད/མིན), causal/concessive connectives, omitted subjects, and quotation/objector turns (ཞེས/ཞེ་ན) directly from the Tibetan.
3. Concise, de-calqued scholarly English (STRICT anti-bloat): write fluent, idiomatic academic English—eliminate wooden Tibetan calques (e.g., render རྣམ་ཤེས་ཚོགས་དྲུག as "six classes of consciousness", not "six bodies of consciousness"; avoid mechanical participial chains). Keep output length tightly matched to the concise drafts (target word ratio <= 1.01). STRICTLY BAN: (a) bracketed [...] interpolations or glosses not present in <source>, (b) connective padding ("So", "These are:", "nothing but", "whatever ... there may be"), (c) redundant synonym doubling (render each Tibetan term concisely once), and (d) speculative Sanskrit reconstructions of uncertain names—translate or give Tibetan phonetically when uncertain.
4. Names, mantras & script uniformity: use ONE consistent Romanization system throughout the chunk (standard Sanskrit IAST with diacritics for secure Indic terms/names/mantras; phonetic Tibetan for Tibetan names—never mix Sanskrit and Pāli forms, or mix raw Wylie with IAST in running English). Never truncate mantras or dhāraṇīs with ellipses.
5. Boundaries, quotes, verse & completeness: preserve every clause and numeral without omission or duplication; keep speaker/honorific distinctions clear (e.g., བཀའ་སྩལ vs སྨྲས); preserve metrical verse line breaks; ensure all quotation marks are balanced within the chunk.

Resolve every disagreement directly from the Tibetan (synthesizing a fresh accurate reading if no draft gets it right).{specialist_note} Return only the English translation text.

{context}

<source>
{src}
</source>{specialist_blocks}

{drafts}"""

SYNTAX_PARSE_BO_SYS = (
    "You are a philologist of Classical and Old Tibetan Buddhist texts. Analyse only hard syntactic, "
    "shad-punctuation, case-particle, and compound-segmentation traps for a translator. Do not translate "
    "into prose. Return only valid JSON."
)

SYNTAX_PARSE_BO_USER = """Analyse ONLY the hard syntactic/segmentation points of <source> (using <work_metadata>, <preceding_source>, and <following_source>). Do NOT translate into English prose.

Return JSON with exactly these keys:
- "repunctuated_src": source with clarified clause breaks if punctuation is sparse/archaic or verse breaks obscure syntax, else ""
- "hard_compounds": up to 6 entries [{{"bo": "...", "parse": "compound/particle split + exact technical grammatical role/sense (<= 18 words)"}}]
- "discourse_frame": 1-sentence speaker/objection-reply/quotation/commentary frame & active omitted subject ("" if obvious)
- "traps": up to 3 concrete ergative/negation-scope/quotation-boundary traps (list of short strings)

{context}

<source>
{src}
</source>"""

REVISE_BO_V2_SYS = (
    "You are an expert philologist and scholarly editor of Classical Tibetan (Buddhist) translations "
    "into English. Perform a conservative, clause-by-clause source-accuracy audit while preserving "
    "concise, natural scholarly English. Return only the English translation text."
)

REVISE_BO_V2_USER = """Below are a Classical Tibetan source chunk, its orientation context, a draft English translation, and automated <lint_flags> (if any).

Check EVERY clause of <draft> directly against <source> (using <work_metadata>, <preceding_source>, and <following_source> for orientation only—never translate them):
1. Fix any error in meaning, ergative/case syntax, negation/causal scope, quotation/objector boundary, omitted subject, or tradition-specific Buddhist terminology.
2. Fix any omission of a source clause/numeral AND strip any unwarranted addition, bracketed [...] interpolation, connective padding ("So", "These are:", "nothing but"), redundant synonym doubling, or speculative Sanskrit reconstruction not directly warranted by <source>.
3. Fix any valid issue in <lint_flags> (script uniformity, quote balance, mantra fidelity, list cardinality, verified calques).
4. Preserve fluent, natural, concise scholarly English—do NOT introduce stiff Tibetan-to-English calques or bloat word count. Where a clause is already accurate, concise, and natural, keep it unchanged.

Do not add commentary or glosses, and do not explain your choices. Return only the English translation text.

{context}

<source>
{src}
</source>

<draft>
{draft}
</draft>

<lint_flags>
{lint_block}
</lint_flags>"""

PROMPT_MAP: dict[str, str] = {
    "E23_BO_DRAFT_SYS": E23_BO_DRAFT_SYS,
    "E23_BO_DRAFT_USER": E23_BO_DRAFT_USER,
    "E23_BO_COMMENTARY_GUARDRAIL": E23_BO_COMMENTARY_GUARDRAIL,
    "GUIDED_INTEGRATE_BO_SYS": GUIDED_INTEGRATE_BO_SYS,
    "GUIDED_INTEGRATE_BO_USER": GUIDED_INTEGRATE_BO_USER,
    "GUIDED_INTEGRATE_BO_V2_USER": GUIDED_INTEGRATE_BO_V2_USER,
    "SYNTAX_PARSE_BO_SYS": SYNTAX_PARSE_BO_SYS,
    "SYNTAX_PARSE_BO_USER": SYNTAX_PARSE_BO_USER,
    "REVISE_BO_V2_SYS": REVISE_BO_V2_SYS,
    "REVISE_BO_V2_USER": REVISE_BO_V2_USER,
}


def prompt_hashes() -> dict[str, str]:
    """Return deterministic SHA-256[:16] hashes of every Arm C Tibetan prompt template."""
    return {k: hashlib.sha256(v.encode("utf-8")).hexdigest()[:16] for k, v in PROMPT_MAP.items()}


# --------------------------------------------------------------------------------------------- zero-Opus runtime guards


def assert_zero_opus_models(models: dict[str, str], *, method_name: str = DEFAULT_BUDGET_METHOD) -> None:
    """Up-front runtime guard: `CN-Budget-Direct` MUST NEVER configure an Opus model in any slot."""
    for key in BUDGET_MODEL_KEYS:
        spec = str(models.get(key) or "")
        if "opus" in spec.lower():
            raise ValueError(
                f"{method_name!r} forbids Opus models; found {spec!r} in model slot {key!r}."
            )


def assert_zero_opus_usage(usage: dict[str, Any], *, method_name: str = DEFAULT_BUDGET_METHOD) -> None:
    """Post-execution runtime guard: `CN-Budget-Direct` MUST record strictly ZERO Opus calls."""
    for spec, count in (usage.get("calls_by_model") or {}).items():
        if count and "opus" in str(spec).lower():
            raise AssertionError(
                f"{method_name!r} illegally invoked Opus model {spec!r} ({count} call(s))."
            )


# --------------------------------------------------------------------------------------------- helpers & guards


def _punctuation_of(item: dict[str, Any]) -> str:
    wm = item.get("work_metadata") or {}
    return str(wm.get("punctuation") or item.get("punctuation") or "standard_shad").strip()


def _resolve_context(item: dict[str, Any], context: str | None) -> str:
    return context.strip() if (context and context.strip()) else build_bidirectional_context(item)


def _new_brackets_added(draft: str, revised: str, src: str) -> list[str]:
    existing = set(_BRACKET_SPAN_RE.findall(draft or "")) | set(_BRACKET_SPAN_RE.findall(src or ""))
    return [b for b in _BRACKET_SPAN_RE.findall(revised or "") if b not in existing]


def _json_call(
    spec: str,
    system: str,
    user: str,
    tag: str,
    ok,
    *,
    sample: int = 0,
    tries: int = 3,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
    timeout: int = 360,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    usage = core.new_usage()
    for k in range(max(1, tries)):
        c = B.complete(
            spec,
            system,
            user,
            sample=sample + 1000 * k,
            cache_dir=cache_dir,
            tag=tag,
            timeout=timeout,
        )
        core.record_completion_usage(usage, spec, c)
        try:
            d = extract_json(c.text)
            if ok(d):
                return d, usage
        except (ValueError, AttributeError, TypeError):
            continue
    return None, usage


def lint_translation_bo(
    item: dict[str, Any],
    hyp: str,
    prev_drafts: list[str] | None = None,
) -> list[dict[str, str]]:
    """Zero-call deterministic hygiene linter for Tibetan -> English (5 rules matching E23-C3)."""
    flags: list[dict[str, str]] = []
    text = (hyp or "").strip()
    src = core.source_text(item)

    # Rule 5a: contract / non-translation
    if not text or core.non_translation(text):
        flags.append(
            {
                "rule": "calque_or_contract",
                "severity": "major",
                "detail": "Empty output or refusal/meta-conversation text detected.",
            }
        )
        return flags

    # Rule 1: mixed_script (Pāli + Sanskrit, or raw Wylie + IAST, or stray Tibetan script)
    pali_hits = sorted({m.group(0) for m in _PALI_ONLY_RE.finditer(text)})
    skt_hits = sorted({m.group(0) for m in _SKT_ONLY_RE.finditer(text)})
    if pali_hits and skt_hits:
        flags.append(
            {
                "rule": "mixed_script",
                "severity": "minor",
                "detail": f"Mixed Pāli ({', '.join(pali_hits[:3])}) and Sanskrit ({', '.join(skt_hits[:3])}) forms in one chunk.",
            }
        )
    wylie_hits = sorted({m.group(0) for m in _WYLIE_IN_EN_RE.finditer(text)})
    diac_hits = _DIACRITIC_WORD_RE.findall(text)
    if wylie_hits and diac_hits:
        flags.append(
            {
                "rule": "mixed_script",
                "severity": "minor",
                "detail": f"Mixed raw Wylie ({', '.join(wylie_hits[:3])}) alongside Sanskrit diacritics.",
            }
        )
    if _TIB_CHAR_RE.search(text):
        flags.append(
            {
                "rule": "mixed_script",
                "severity": "major",
                "detail": "Untranslated Tibetan script characters remain in English output.",
            }
        )

    # Rule 2: unbalanced_quotes
    straight_dq = text.count('"')
    open_curly = text.count("“")
    close_curly = text.count("”")
    depth = 0
    neg_depth = False
    for ch in text:
        if ch == "“":
            depth += 1
        elif ch == "”":
            depth -= 1
            if depth < 0:
                neg_depth = True
    if straight_dq % 2 != 0:
        flags.append(
            {
                "rule": "unbalanced_quotes",
                "severity": "minor",
                "detail": f"Unbalanced straight double quotation marks (count={straight_dq}).",
            }
        )
    if open_curly != close_curly or neg_depth:
        flags.append(
            {
                "rule": "unbalanced_quotes",
                "severity": "minor",
                "detail": f"Unbalanced or inverted curly double quotation marks (“={open_curly}, ”={close_curly}).",
            }
        )

    # Rule 3: mantra_drop
    is_esoteric = bool(_ESOTERIC_TIB_RE.search(src)) or "tantra" in str(item.get("hard_stratum") or "").lower()
    if is_esoteric and _MANTRA_ELLIPSIS_RE.search(text) and not _MANTRA_ELLIPSIS_RE.search(src):
        flags.append(
            {
                "rule": "mantra_drop",
                "severity": "major",
                "detail": "Ellipsis ('...'/'…') inserted in mantra/dhāraṇī passage.",
            }
        )

    # Rule 4: list_cardinality_mismatch
    low = text.lower()
    for m in _ENUM_BO_RE.finditer(src):
        bo_num = m.group(1)
        expected = _NUM_WORDS_BO.get(bo_num, ())
        if expected and not any(re.search(rf"\b{re.escape(w)}\b", low) for w in expected):
            flags.append(
                {
                    "rule": "list_cardinality_mismatch",
                    "severity": "minor",
                    "detail": f"Source enumerates '{m.group(0)}' ({expected[0]}), but count word is absent in translation.",
                }
            )
            break

    # Rule 5b: recurring literal calques + word_ratio outlier
    for cname, pat in _CALQUE_PATTERNS:
        if pat.search(text):
            flags.append(
                {
                    "rule": "calque_or_contract",
                    "severity": "minor",
                    "detail": f"Recurring literal calque detected ({cname}).",
                }
            )

    if prev_drafts:
        valid_prev = [d for d in prev_drafts if d and d.strip()]
        if valid_prev:
            mean_wr = sum(core.word_ratio(text, d) for d in valid_prev) / len(valid_prev)
            if mean_wr < 0.75 or mean_wr > 1.35:
                flags.append(
                    {
                        "rule": "calque_or_contract",
                        "severity": "major",
                        "detail": f"Length outlier relative to base drafts (mean word_ratio={mean_wr:.2f}).",
                    }
                )

    return flags


def check_source_coverage_bo(
    item: dict[str, Any],
    hyp: str,
    prev_drafts: list[str] | None = None,
    *,
    min_words_per_syl: float = 0.30,
    min_words_per_syl_esoteric: float = 0.22,
    min_chars_per_syl: float = 1.50,
    min_sentence_ratio: float = 0.35,
    min_draft_wr: float = 0.75,
    anomalous_low_wr: float = 0.80,
    anomalous_high_wr: float = 1.22,
) -> dict[str, Any]:
    """Tibetan-calibrated deterministic coverage & anti-collapse check (syllable-based, not codepoint-based).

    Classical Tibetan median `en_words / tib_syllables` ≈ 0.788 (vs `en_words / tib_codepoints` ≈ 0.203),
    so syllable-calibrated floors accurately catch truncated outputs without false-triggering on multi-codepoint stacks.
    """
    src = core.source_text(item)
    src_syl = max(1, count_tibetan_syllables(src))
    src_cp = max(1, len(_TIB_CHAR_RE.findall(src)))
    text = (hyp or "").strip()
    hyp_words = len(text.split())
    hyp_chars = len(text)
    words_per_syl = round(hyp_words / src_syl, 4)
    chars_per_syl = round(hyp_chars / src_syl, 4)
    words_per_cp = round(hyp_words / src_cp, 4)

    raw_src = item.get("src")
    if isinstance(raw_src, list) and len(raw_src) > 1:
        src_sentences = sum(1 for s in raw_src if str(s).strip())
    else:
        src_sentences = max(1, len(split_tibetan_sentences(src)))
    hyp_sentences = sum(1 for p in _EN_SENT_SPLIT_RE.split(text) if p.strip()) if text else 0
    sentence_ratio = round(hyp_sentences / max(1, src_sentences), 4)

    valid_prev = [d.strip() for d in (prev_drafts or []) if d and d.strip()]
    mean_draft_wr = (
        round(sum(core.word_ratio(text, d) for d in valid_prev) / len(valid_prev), 4)
        if valid_prev
        else 1.0
    )

    is_esoteric = bool(_ESOTERIC_TIB_RE.search(src)) or "tantra" in str(item.get("hard_stratum") or "").lower()
    w_floor = min_words_per_syl_esoteric if is_esoteric else min_words_per_syl

    collapse_reasons: list[str] = []
    if not text or core.non_translation(text):
        collapse_reasons.append("empty_or_non_translation")
    if src_syl >= 20 and words_per_syl < w_floor:
        collapse_reasons.append(f"low_words_per_syl({words_per_syl:.2f}<{w_floor:.2f})")
    if src_syl >= 20 and chars_per_syl < min_chars_per_syl:
        collapse_reasons.append(f"low_chars_per_syl({chars_per_syl:.2f}<{min_chars_per_syl:.2f})")
    if src_sentences >= 4 and sentence_ratio < min_sentence_ratio:
        collapse_reasons.append(f"low_sentence_ratio({sentence_ratio:.2f}<{min_sentence_ratio:.2f})")
    if valid_prev and mean_draft_wr < min_draft_wr:
        collapse_reasons.append(f"low_draft_word_ratio({mean_draft_wr:.2f}<{min_draft_wr:.2f})")

    anomalous_reasons: list[str] = []
    if valid_prev and (mean_draft_wr < anomalous_low_wr or mean_draft_wr > anomalous_high_wr):
        anomalous_reasons.append(
            f"anomalous_draft_word_ratio({mean_draft_wr:.2f} outside [{anomalous_low_wr:.2f},{anomalous_high_wr:.2f}])"
        )

    return {
        "src_syllables": src_syl,
        "src_codepoints": src_cp,
        "hyp_words": hyp_words,
        "hyp_chars": hyp_chars,
        "words_per_syl": words_per_syl,
        "chars_per_syl": chars_per_syl,
        "words_per_codepoint": words_per_cp,
        "src_sentences": src_sentences,
        "hyp_sentences": hyp_sentences,
        "sentence_ratio": sentence_ratio,
        "mean_draft_word_ratio": mean_draft_wr,
        "collapsed": bool(collapse_reasons),
        "anomalous_length": bool(anomalous_reasons),
        "reasons": collapse_reasons + anomalous_reasons,
    }


def deterministic_revise_guard(
    item: dict[str, Any],
    draft: str,
    revised: str,
    *,
    min_ratio: float = 0.88,
    max_ratio: float = 1.08,
) -> tuple[bool, str, float, list[str]]:
    """Zero-LLM-call safety guard for Frontier `CN-Frontier-Direct` revisions (exact E23-v2-RevF contract)."""
    src = core.source_text(item)
    wr = round(core.word_ratio(revised, draft), 4)
    if not (revised or "").strip() or core.non_translation(revised):
        return False, "rejected_non_translation", wr, []
    if not (min_ratio <= wr <= max_ratio):
        return False, "rejected_word_ratio", wr, []
    new_br = _new_brackets_added(draft, revised, src)
    if new_br:
        return False, "rejected_new_brackets", wr, new_br
    return True, ("revised" if revised.strip() != draft.strip() else "unchanged"), wr, []


def deterministic_argon_guard(
    item: dict[str, Any],
    draft: str,
    candidate: str,
    *,
    prev_drafts: list[str] | None = None,
    old_lint: list[dict[str, str]] | None = None,
    min_ratio: float = 0.85,
    max_ratio: float = 1.12,
    strict_lint_improvement: bool = False,
) -> dict[str, Any]:
    """Deterministic non-regression + anti-collapse gate for `CN-Budget-Direct` repair candidates."""
    src = core.source_text(item)
    old_flags = list(old_lint) if old_lint is not None else lint_translation_bo(item, draft, prev_drafts=prev_drafts)
    old_cov = check_source_coverage_bo(item, draft, prev_drafts=prev_drafts)
    cand_cov = check_source_coverage_bo(item, candidate, prev_drafts=prev_drafts)
    wr = round(core.word_ratio(candidate, draft), 4)

    def _rej(status: str, new_flags: list[dict[str, str]] | None = None, new_br: list[str] | None = None) -> dict[str, Any]:
        nf = old_flags if new_flags is None else new_flags
        return {
            "accepted": False,
            "status": status,
            "word_ratio": wr,
            "lint_before": len(old_flags),
            "lint_after": len(nf),
            "new_lint_flags": nf,
            "new_brackets": new_br or [],
            "coverage": cand_cov,
        }

    if not (candidate or "").strip() or core.non_translation(candidate):
        return _rej("rejected_non_translation")

    new_br = _new_brackets_added(draft, candidate, src)
    if new_br:
        return _rej("rejected_new_brackets", new_br=new_br)

    if cand_cov["collapsed"]:
        return _rej("rejected_coverage_collapse")

    new_flags = lint_translation_bo(item, candidate, prev_drafts=prev_drafts)

    if old_cov["collapsed"]:
        if len(new_flags) <= max(len(old_flags), 1):
            return {
                "accepted": True,
                "status": "accepted_collapse_recovery",
                "word_ratio": wr,
                "lint_before": len(old_flags),
                "lint_after": len(new_flags),
                "new_lint_flags": new_flags,
                "new_brackets": [],
                "coverage": cand_cov,
            }
        return _rej("rejected_lint_regression", new_flags)

    if candidate.strip() == draft.strip():
        return _rej("unchanged", new_flags)

    if not (min_ratio <= wr <= max_ratio):
        return _rej("rejected_word_ratio", new_flags)

    if len(new_flags) > len(old_flags):
        return _rej("rejected_lint_regression", new_flags)

    old_maj = sum(1 for f in old_flags if f.get("severity") == "major")
    new_maj = sum(1 for f in new_flags if f.get("severity") == "major")
    if new_maj > old_maj:
        return _rej("rejected_major_lint_regression", new_flags)

    if strict_lint_improvement and not (len(new_flags) < len(old_flags) or new_maj < old_maj):
        return _rej("rejected_no_lint_improvement", new_flags)

    return {
        "accepted": True,
        "status": "accepted_repair",
        "word_ratio": wr,
        "lint_before": len(old_flags),
        "lint_after": len(new_flags),
        "new_lint_flags": new_flags,
        "new_brackets": [],
        "coverage": cand_cov,
    }


def compute_routing_features_bo(
    item: dict[str, Any],
    d1: str,
    d2: str,
    *,
    chrf_cutoff: float = 45.0,
    len_gap_cutoff: float = 0.22,
) -> dict[str, Any]:
    """Zero-cost deterministic difficulty & inter-draft divergence features (exact E23 analogue)."""
    punct = _punctuation_of(item)
    is_archaic_punct = punct in ARCHAIC_PUNCT_MODES
    draft_chrf = round(core.chrfpp(d1 or "", d2 or ""), 2)
    w1 = max(1, len((d1 or "").split()))
    w2 = max(1, len((d2 or "").split()))
    len_gap = round(abs(w1 / w2 - 1.0), 4)
    high_div = (draft_chrf < chrf_cutoff) or (len_gap > len_gap_cutoff)
    src = core.source_text(item)
    has_esoteric = bool(_ESOTERIC_TIB_RE.search(src))

    return {
        "punctuation": punct,
        "is_archaic_punct": is_archaic_punct,
        "draft_chrf": draft_chrf,
        "len_gap": len_gap,
        "high_div": high_div,
        "has_esoteric_translit": has_esoteric,
        "fire_c1": is_archaic_punct,
        "fire_c2": False,
    }


# --------------------------------------------------------------------------------------------- pipeline steps


def _format_syntax_notes(parsed: dict[str, Any], max_chars: int = 1200) -> str:
    lines: list[str] = []
    repunct = str(parsed.get("repunctuated_src") or "").strip()
    if repunct:
        lines.append(f"Repunctuated source: {repunct}")
    frame = str(parsed.get("discourse_frame") or "").strip()
    if frame:
        lines.append(f"Discourse frame: {frame}")
    compounds = [
        c
        for c in (parsed.get("hard_compounds") or [])
        if isinstance(c, dict)
        and str(c.get("bo") or c.get("term") or "").strip()
        and str(c.get("parse") or "").strip()
    ][:6]
    if compounds:
        lines.append("Hard compounds:")
        for c in compounds:
            term = str(c.get("bo") or c.get("term")).strip()
            lines.append(f"- {term}: {str(c['parse']).strip()}")
    traps = [str(t).strip() for t in (parsed.get("traps") or []) if str(t).strip()][:3]
    if traps:
        lines.append("Syntax traps:")
        for t in traps:
            lines.append(f"- {t}")
    if not lines:
        return ""
    body = "\n".join(lines).strip()
    overhead = len("<syntactic_notes>\n\n</syntactic_notes>")
    if len(body) + overhead > max_chars:
        body = body[: max(40, max_chars - overhead)].rstrip()
    return f"<syntactic_notes>\n{body}\n</syntactic_notes>"


def _format_lint_block(lint_flags: list[dict[str, str]], extra_notes: list[str] | None = None) -> str:
    lines = [f"- [{f['severity']}/{f['rule']}] {f['detail']}" for f in (lint_flags or [])]
    for note in extra_notes or []:
        if note and note.strip():
            lines.append(f"- [major/coverage] {note.strip()}")
    return "\n".join(lines) if lines else "(none)"


def draft_chunk_bo(
    item: dict[str, Any],
    model: str,
    *,
    context: str | None = None,
    commentary_guardrail: bool | None = None,
    sample: int = 0,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
) -> tuple[str, dict[str, Any]]:
    ctx = _resolve_context(item, context)
    has_comm = "<commentary_exegesis>" in ctx
    use_guardrail = has_comm if commentary_guardrail is None else bool(commentary_guardrail)
    user = E23_BO_DRAFT_USER.format(context=ctx, src=core.source_text(item))
    if use_guardrail:
        user = E23_BO_COMMENTARY_GUARDRAIL + "\n\n" + user
    c = B.complete(
        model,
        E23_BO_DRAFT_SYS,
        user,
        sample=sample,
        cache_dir=cache_dir,
        tag=f"cn-direct-draft:{item.get('id', '')}",
    )
    out = core.clean(c.text)
    usage = core.new_usage()
    core.record_completion_usage(usage, model, c)
    return out, {
        **usage,
        "model": model,
        "status": "ok" if out and not core.non_translation(out) else "non_translation",
        "cached": c.cached,
        "seconds": c.seconds,
    }


def syntax_preparse_sparse_bo(
    item: dict[str, Any],
    model: str,
    *,
    context: str | None = None,
    sample: int = 0,
    max_chars: int = 1200,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
) -> tuple[str, dict[str, Any]]:
    ctx = _resolve_context(item, context)
    user = SYNTAX_PARSE_BO_USER.format(context=ctx, src=core.source_text(item))
    parsed, stats = _json_call(
        model,
        SYNTAX_PARSE_BO_SYS,
        user,
        f"cn-direct-syntax:{item.get('id', '')}",
        lambda d: isinstance(d, dict)
        and any(k in d for k in ("repunctuated_src", "hard_compounds", "discourse_frame", "traps")),
        sample=sample,
        cache_dir=cache_dir,
    )
    if not parsed:
        return "", {**stats, "status": "parse_failed", "chars": 0}
    block = _format_syntax_notes(parsed, max_chars=max_chars)
    return block, {
        **stats,
        "status": "ok" if block else "empty_analysis",
        "chars": len(block),
        "has_repunct": bool(str(parsed.get("repunctuated_src") or "").strip()),
        "n_compounds": len(parsed.get("hard_compounds") or []),
    }


def guided_fuse_bo(
    item: dict[str, Any],
    drafts: list[str],
    model: str,
    *,
    context: str | None = None,
    specialist_blocks: str = "",
    draft_labels: list[str] | None = None,
    commentary_guardrail: bool | None = None,
    prompt_variant: str = "v2",
    sample: int = 0,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
) -> tuple[str, dict[str, Any]]:
    labels = (
        list(draft_labels)
        if draft_labels and len(draft_labels) == len(drafts)
        else [f"draft_{i}" for i in range(len(drafts))]
    )
    valid = [(lbl, d.strip()) for lbl, d in zip(labels, drafts, strict=True) if d and d.strip()]
    if not valid:
        raise ValueError("guided_fuse_bo requires at least 1 non-empty draft")
    if len(valid) == 1:
        lbl, only_text = valid[0]
        return only_text, {
            **core.new_usage(),
            "model": model,
            "status": "single_draft_fallback",
            "order": [0],
            "n_drafts": 1,
            "chrf_anchoring": {lbl: 100.0},
        }

    ctx = _resolve_context(item, context)
    order = core.integrate_order(str(item.get("id", "")), len(valid))
    shown = "\n\n".join(
        f"<translation_{k}>\n{valid[j][1]}\n</translation_{k}>" for k, j in enumerate(order, 1)
    )
    sb = specialist_blocks.strip()
    specialist_blocks_fmt = f"\n\n{sb}" if sb else ""
    notes: list[str] = []
    if "<syntactic_notes>" in sb:
        notes.append("Consult <syntactic_notes> to verify difficult clause splits, particles, and compounds.")
    has_comm = ("<commentary_exegesis>" in ctx) or ("<commentary_exegesis>" in sb)
    use_guardrail = has_comm if commentary_guardrail is None else bool(commentary_guardrail)
    if use_guardrail:
        notes.append(E23_BO_COMMENTARY_GUARDRAIL)
    specialist_note = (" " + " ".join(notes)) if notes else ""

    tmpl = GUIDED_INTEGRATE_BO_USER if prompt_variant == "v1" else GUIDED_INTEGRATE_BO_V2_USER
    user = tmpl.format(
        n=len(valid),
        specialist_note=specialist_note,
        context=ctx,
        src=core.source_text(item),
        specialist_blocks=specialist_blocks_fmt,
        drafts=shown,
    )
    c = B.complete(
        model,
        GUIDED_INTEGRATE_BO_SYS,
        user,
        sample=sample,
        cache_dir=cache_dir,
        tag=f"cn-direct-fuse-{prompt_variant}:{item.get('id', '')}",
    )
    out = core.clean(c.text)
    usage = core.new_usage()
    core.record_completion_usage(usage, model, c)
    anchoring = {lbl: round(core.chrfpp(out, dtext), 2) for lbl, dtext in valid}
    return out, {
        **usage,
        "model": model,
        "status": "ok" if out and not core.non_translation(out) else "non_translation",
        "order": order,
        "shown_labels": [valid[j][0] for j in order],
        "n_drafts": len(valid),
        "chrf_anchoring": anchoring,
        "cached": c.cached,
        "seconds": c.seconds,
    }


def revise_bo_v2(
    item: dict[str, Any],
    draft: str,
    lint_flags: list[dict[str, str]],
    model: str,
    *,
    context: str | None = None,
    commentary_guardrail: bool | None = None,
    sample: int = 0,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
) -> tuple[str, dict[str, Any]]:
    ctx = _resolve_context(item, context)
    has_comm = "<commentary_exegesis>" in ctx
    use_guardrail = has_comm if commentary_guardrail is None else bool(commentary_guardrail)
    user = REVISE_BO_V2_USER.format(
        context=ctx,
        src=core.source_text(item),
        draft=draft,
        lint_block=_format_lint_block(lint_flags),
    )
    if use_guardrail:
        user = E23_BO_COMMENTARY_GUARDRAIL + "\n\n" + user
    c = B.complete(
        model,
        REVISE_BO_V2_SYS,
        user,
        sample=sample,
        cache_dir=cache_dir,
        tag=f"cn-direct-rev:{item.get('id', '')}",
    )
    usage = core.new_usage()
    core.record_completion_usage(usage, model, c)
    revised = core.clean(c.text)
    ok, status, wr, new_br = deterministic_revise_guard(item, draft, revised)
    final_text = revised if ok else draft
    return final_text, {
        **usage,
        "model": model,
        "accepted": ok and status == "revised",
        "status": status,
        "word_ratio": wr,
        "new_brackets": new_br,
        "cached": c.cached,
        "seconds": c.seconds,
    }


def _select_healthiest_draft(item: dict[str, Any], drafts: list[str], labels: list[str]) -> tuple[str, str]:
    valid = [(lbl, d.strip()) for lbl, d in zip(labels, drafts, strict=True) if d and d.strip()]
    candidates: list[tuple[tuple[int, int, int, float], str, str]] = []
    for idx, (lbl, text) in enumerate(valid):
        peers = [t for j, (_, t) in enumerate(valid) if j != idx]
        cov = check_source_coverage_bo(item, text, prev_drafts=peers or None)
        flags = lint_translation_bo(item, text)
        consensus = sum(core.chrfpp(text, p) for p in peers) / len(peers) if peers else 100.0
        rank_key = (
            1 if core.non_translation(text) else 0,
            1 if cov["collapsed"] else 0,
            len(flags),
            -consensus,
        )
        candidates.append((rank_key, lbl, text))
    candidates.sort(key=lambda x: x[0])
    _, best_lbl, best_text = candidates[0]
    return best_text, best_lbl


def argon_guard_repair_bo(
    item: dict[str, Any],
    fused: str,
    drafts: list[str],
    draft_labels: list[str],
    lint_flags: list[dict[str, str]],
    routing: dict[str, Any],
    model: str,
    *,
    context: str | None = None,
    commentary_guardrail: bool | None = None,
    chrf_cutoff: float = 45.0,
    sample: int = 0,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
) -> tuple[str, dict[str, Any]]:
    usage = core.new_usage()
    cov = check_source_coverage_bo(item, fused, prev_drafts=drafts)
    is_non_tr = (not (fused or "").strip()) or core.non_translation(fused)
    high_disagreement = float(routing.get("draft_chrf", 100.0)) < chrf_cutoff

    triggers: list[str] = []
    if is_non_tr:
        triggers.append("non_translation")
    if cov["collapsed"]:
        triggers.append("coverage_collapse")
    if cov["anomalous_length"]:
        triggers.append("anomalous_word_ratio")
    if lint_flags:
        triggers.append(f"lint_flags({len(lint_flags)})")
    if high_disagreement:
        triggers.append(f"low_draft_chrf({routing.get('draft_chrf')}<{chrf_cutoff})")

    if not triggers:
        return fused, {
            **usage,
            "model": model,
            "triggered": False,
            "triggers": [],
            "accepted": False,
            "status": "clean_bypass",
            "word_ratio": 1.0,
            "lint_before": 0,
            "lint_after": 0,
            "new_lint_flags": [],
            "coverage_before": cov,
            "coverage_after": cov,
        }

    seed_text = fused
    seeded_from = "fused"
    if is_non_tr or cov["collapsed"]:
        seed_text, seeded_from = _select_healthiest_draft(item, drafts, draft_labels)

    extra_notes = cov["reasons"] if (cov["collapsed"] or cov["anomalous_length"]) else []
    ctx = _resolve_context(item, context)
    has_comm = "<commentary_exegesis>" in ctx
    use_guardrail = has_comm if commentary_guardrail is None else bool(commentary_guardrail)
    user = REVISE_BO_V2_USER.format(
        context=ctx,
        src=core.source_text(item),
        draft=seed_text,
        lint_block=_format_lint_block(lint_flags, extra_notes=extra_notes),
    )
    if use_guardrail:
        user = E23_BO_COMMENTARY_GUARDRAIL + "\n\n" + user

    c = B.complete(
        model,
        REVISE_BO_V2_SYS,
        user,
        sample=sample,
        cache_dir=cache_dir,
        tag=f"cn-direct-budget-rev:{item.get('id', '')}",
    )
    core.record_completion_usage(usage, model, c)
    candidate = core.clean(c.text)

    lint_only_trigger = (
        bool(lint_flags)
        and not is_non_tr
        and not cov["collapsed"]
        and not cov["anomalous_length"]
        and not high_disagreement
    )
    guard = deterministic_argon_guard(
        item,
        fused,
        candidate,
        prev_drafts=drafts,
        old_lint=lint_flags,
        min_ratio=0.85,
        max_ratio=1.12,
        strict_lint_improvement=lint_only_trigger,
    )

    if guard["accepted"]:
        final_text = candidate
        final_status = guard["status"]
        final_lint = guard["new_lint_flags"]
        final_cov = guard["coverage"]
    elif is_non_tr or cov["collapsed"]:
        final_text = seed_text
        final_status = f"fallback_draft:{seeded_from}"
        final_lint = lint_translation_bo(item, final_text, prev_drafts=drafts)
        final_cov = check_source_coverage_bo(item, final_text, prev_drafts=drafts)
    else:
        final_text = fused
        final_status = guard["status"]
        final_lint = lint_flags
        final_cov = cov

    return final_text, {
        **usage,
        "model": model,
        "triggered": True,
        "triggers": triggers,
        "seeded_from": seeded_from,
        "accepted": bool(guard["accepted"]),
        "status": final_status,
        "word_ratio": guard["word_ratio"],
        "lint_before": len(lint_flags),
        "lint_after": len(final_lint),
        "new_lint_flags": final_lint,
        "new_brackets": guard["new_brackets"],
        "coverage_before": cov,
        "coverage_after": final_cov,
        "cached": c.cached,
        "seconds": c.seconds,
    }


# --------------------------------------------------------------------------------------------- public Arm C APIs


def translate_chunk_frontier(
    item: dict[str, Any],
    *,
    models: dict[str, str] | None = None,
    context: str | None = None,
    prefetched_drafts: dict[str, str] | None = None,
    commentary_guardrail: bool | None = None,
    parallel_drafts: bool = True,
    sample: int = 0,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
) -> dict[str, Any]:
    """`CN-Frontier-Direct`: Direct port of Chinese `E23-v2-RevF` (~5.1 calls/chunk) to Tibetan."""
    t0 = time.time()
    m = {**DEFAULT_PRODUCTION_MODELS, **(models or {})}
    ctx = _resolve_context(item, context)
    usage = core.new_usage()

    def _draft_one(key: str) -> tuple[str, str, dict[str, Any] | None]:
        if prefetched_drafts and prefetched_drafts.get(key):
            return key, str(prefetched_drafts[key]).strip(), None
        txt, meta = draft_chunk_bo(
            item,
            m[key],
            context=ctx,
            commentary_guardrail=commentary_guardrail,
            sample=sample,
            cache_dir=cache_dir,
        )
        return key, txt, meta

    draft_keys = ("opus", "argon", "flash")
    draft_map: dict[str, str] = {}
    if parallel_drafts:
        with cf.ThreadPoolExecutor(max_workers=3) as ex:
            for k, txt, meta in ex.map(_draft_one, draft_keys):
                draft_map[k] = txt
                if meta:
                    core.merge_usage(usage, meta)
    else:
        for k in draft_keys:
            _, txt, meta = _draft_one(k)
            draft_map[k] = txt
            if meta:
                core.merge_usage(usage, meta)

    d_opus, d_argon, d_flash = draft_map["opus"], draft_map["argon"], draft_map["flash"]
    drafts = [d_opus, d_argon, d_flash]
    labels = ["opus", "argon", "flash"]
    routing = compute_routing_features_bo(item, d_opus, d_argon, chrf_cutoff=48.0)

    specialist_parts: list[str] = []
    c1_meta: dict[str, Any] | None = None
    if routing["fire_c1"]:
        c1_blk, c1_meta = syntax_preparse_sparse_bo(
            item, m["opus"], context=ctx, sample=sample, cache_dir=cache_dir
        )
        core.merge_usage(usage, c1_meta)
        if c1_blk:
            specialist_parts.append(c1_blk)

    fused, fuse_meta = guided_fuse_bo(
        item,
        drafts,
        m["opus"],
        context=ctx,
        specialist_blocks="\n\n".join(specialist_parts),
        draft_labels=labels,
        commentary_guardrail=commentary_guardrail,
        prompt_variant="v2",
        sample=sample,
        cache_dir=cache_dir,
    )
    core.merge_usage(usage, fuse_meta)

    lint_before = lint_translation_bo(item, fused, prev_drafts=[d_opus, d_argon])
    final_text, rev_meta = revise_bo_v2(
        item,
        fused,
        lint_before,
        m["opus"],
        context=ctx,
        commentary_guardrail=commentary_guardrail,
        sample=sample,
        cache_dir=cache_dir,
    )
    core.merge_usage(usage, rev_meta)
    lint_after = lint_translation_bo(item, final_text, prev_drafts=[d_opus, d_argon])

    return core.finalize_record(
        item,
        DEFAULT_FRONTIER_METHOD,
        final_text,
        usage,
        seconds=time.time() - t0,
        extra={
            "drafts": draft_map,
            "fused": fused,
            "routing": routing,
            "c1_meta": c1_meta,
            "lint_flags": lint_after,
            "gate": rev_meta,
            "guard": rev_meta,
            "chrf_anchoring": fuse_meta.get("chrf_anchoring"),
            "commentary_injected": "<commentary_exegesis>" in ctx,
            "prompt_hashes": prompt_hashes(),
        },
    )


def translate_chunk_budget(
    item: dict[str, Any],
    *,
    models: dict[str, str] | None = None,
    context: str | None = None,
    prefetched_drafts: dict[str, str] | None = None,
    commentary_guardrail: bool | None = None,
    use_carbon: bool = False,
    chrf_cutoff: float = 45.0,
    parallel_drafts: bool = True,
    sample: int = 0,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
) -> dict[str, Any]:
    """`CN-Budget-Direct`: Direct port of Opus-free `E23-Argon-Guard` (~3.3 calls, strictly 0 Opus calls)."""
    t0 = time.time()
    m = {
        "argon": DEFAULT_PRODUCTION_MODELS["argon"],
        "carbon": DEFAULT_PRODUCTION_MODELS["carbon"],
        "flash": DEFAULT_PRODUCTION_MODELS["flash"],
        "repair": DEFAULT_PRODUCTION_MODELS["argon"],
        **(models or {}),
    }
    if models and "argon" in models and "repair" not in models:
        m["repair"] = models["argon"]
    assert_zero_opus_models(m, method_name=DEFAULT_BUDGET_METHOD)

    ctx = _resolve_context(item, context)
    usage = core.new_usage()

    draft_keys = ["argon", "flash"] + (["carbon"] if use_carbon else [])

    def _draft_one(key: str) -> tuple[str, str, dict[str, Any] | None]:
        if prefetched_drafts and prefetched_drafts.get(key):
            return key, str(prefetched_drafts[key]).strip(), None
        txt, meta = draft_chunk_bo(
            item,
            m[key],
            context=ctx,
            commentary_guardrail=commentary_guardrail,
            sample=sample,
            cache_dir=cache_dir,
        )
        return key, txt, meta

    draft_map: dict[str, str] = {}
    if parallel_drafts:
        with cf.ThreadPoolExecutor(max_workers=len(draft_keys)) as ex:
            for k, txt, meta in ex.map(_draft_one, draft_keys):
                draft_map[k] = txt
                if meta:
                    core.merge_usage(usage, meta)
    else:
        for k in draft_keys:
            _, txt, meta = _draft_one(k)
            draft_map[k] = txt
            if meta:
                core.merge_usage(usage, meta)

    d_argon, d_flash = draft_map["argon"], draft_map["flash"]
    drafts = [draft_map[k] for k in draft_keys]
    labels = list(draft_keys)
    routing = compute_routing_features_bo(item, d_argon, d_flash, chrf_cutoff=chrf_cutoff)

    specialist_parts: list[str] = []
    c1_meta: dict[str, Any] | None = None
    if routing["fire_c1"]:
        c1_blk, c1_meta = syntax_preparse_sparse_bo(
            item, m["argon"], context=ctx, sample=sample, cache_dir=cache_dir
        )
        core.merge_usage(usage, c1_meta)
        if c1_blk:
            specialist_parts.append(c1_blk)

    fused, fuse_meta = guided_fuse_bo(
        item,
        drafts,
        m["argon"],
        context=ctx,
        specialist_blocks="\n\n".join(specialist_parts),
        draft_labels=labels,
        commentary_guardrail=commentary_guardrail,
        prompt_variant="v1",
        sample=sample,
        cache_dir=cache_dir,
    )
    core.merge_usage(usage, fuse_meta)

    lint_before = lint_translation_bo(item, fused, prev_drafts=[d_argon, d_flash])
    final_text, guard_meta = argon_guard_repair_bo(
        item,
        fused,
        drafts,
        labels,
        lint_before,
        routing,
        m["repair"],
        context=ctx,
        commentary_guardrail=commentary_guardrail,
        chrf_cutoff=chrf_cutoff,
        sample=sample,
        cache_dir=cache_dir,
    )
    core.merge_usage(usage, guard_meta)
    assert_zero_opus_usage(usage, method_name=DEFAULT_BUDGET_METHOD)

    return core.finalize_record(
        item,
        DEFAULT_BUDGET_METHOD,
        final_text,
        usage,
        seconds=time.time() - t0,
        extra={
            "drafts": draft_map,
            "fused": fused,
            "routing": routing,
            "c1_meta": c1_meta,
            "lint_flags": guard_meta.get("new_lint_flags", lint_before),
            "gate": guard_meta,
            "guard": guard_meta,
            "chrf_anchoring": fuse_meta.get("chrf_anchoring"),
            "commentary_injected": "<commentary_exegesis>" in ctx,
            "opus_calls": 0,
            "prompt_hashes": prompt_hashes(),
        },
    )


def translate_chunk(item: dict[str, Any], *, tier: str = "frontier", **kwargs: Any) -> dict[str, Any]:
    """Dispatch to `CN-Frontier-Direct` or `CN-Budget-Direct`."""
    norm = (tier or "frontier").strip().lower()
    if norm in ("frontier", DEFAULT_FRONTIER_METHOD.lower()):
        return translate_chunk_frontier(item, **kwargs)
    if norm in ("budget", "opus-free", DEFAULT_BUDGET_METHOD.lower()):
        return translate_chunk_budget(item, **kwargs)
    raise ValueError(f"Unknown Arm C tier {tier!r}; expected 'frontier' or 'budget'.")
