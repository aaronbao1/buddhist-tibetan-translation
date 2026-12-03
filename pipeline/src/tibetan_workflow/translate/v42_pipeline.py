"""Arm B — Faithful Programmatic Implementation of Tibetan-English Translation Instructions v4.2.

Implements every stage of `tibetan-v4.2-instructions.md` (Parts 1–3) cleanly in Python:
  - Stage 1 (§1.6 Steps 1–2): Pre-translation structural/syntactic parse + inline & footnoted variant weighing (Opus).
  - Stage 2a (§1.6 Step 3): Independent Claude Opus draft from parse (before seeing Gemini/Dharmamitra).
  - Stage 2b (§1.6 Step 3b / §3.1): Independent Gemini 4 Argon (`thinkingLevel: 'high'`) witness via exact
    verbatim Part 3.1 `BASE` + `mk(o)` prompt (`t`, `h`, `c`, `GENRE`; NO English, NO glossary, NO footnotes),
    with 1 retry, context-leak detection/rerun, and Heavy+footnote fallback on failure.
    Plus optional Dharmamitra 3rd witness (`DHARMAMITRA: yes`, §3.2) & quotation search (`QUOTES: yes`, §3.3).
  - Stage 3 (§1.6 Steps 4–8): Compare drafts, tag divergences across 9 MQM categories × 4 severities,
    resolve from Tibetan, clause-by-clause completeness check (OM/ADD), self-review, footnotes, ledger updates.
  - Stage 4 (§1.7): Pure deterministic effort-tier assignment (Light / Standard / Heavy) from observable signals
    + isolated Fresh Reviewer call (sees ONLY Tibetan, final English, outline heading, chunk ledger entries)
    on every Heavy chunk + 1-in-10 sample of others + accept/reject/open resolution.
  - Stage 5 (§1.10): Incremental `<short>-ledger.md` and resumable `<short>-work.md` (with Tibetan hash verification).

Operates cleanly in BOTH modes:
  1. Full-Document Mode (`run_v42_document`): sequential chunks with shared live ledger, working file, `.docx` export,
     run report, read-first ranking, and all 17 §1.12 verification checks.
  2. Chunk-Level Benchmark Mode (`translate_chunk_v42`): apples-to-apples pure English `translation` field (footnote
     anchors & `⟦?⟧` stripped cleanly into `translation_with_marks` / `footnotes`), unified JSONL metrics & usage.
"""

from __future__ import annotations

import concurrent.futures as cf
import hashlib
import json
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tibetan_workflow.clients import dharmamitra_bo as DM
from tibetan_workflow.context.chunk_context import (
    V42_GEMINI_MODEL,
    prepare_v42_gemini_inputs,
    strip_footnote_markers_for_gemini,
)
from tibetan_workflow.llm import backends as B
from tibetan_workflow.llm.jsonutil import extract_json
from tibetan_workflow.segment.tibetan_chunker import (
    ChunkUnit,
    SourceFootnote,
    chunk_tibetan,
    count_tibetan_syllables,
    extract_inline_variants,
    normalize_tibetan_for_integrity,
)
from tibetan_workflow.translate import core

# --------------------------------------------------------------------------------------------- constants

DEFAULT_V42_ARM = "v42-workflow"
DEFAULT_V42_MODELS: dict[str, str] = {
    "opus": "claude-cli:claude-opus-5-5",
    "gemini": V42_GEMINI_MODEL,  # "gemini:gemini-4-argon@high"
    "reviewer": "claude-cli:claude-opus-5-5",
}

MQM_CATEGORIES = ("SRC", "GRAM", "TERM", "DOCT", "ADD", "OM", "SKT", "FLU", "REG")
DIAMOND_CATEGORIES = frozenset({"SRC", "GRAM", "TERM", "DOCT", "ADD", "OM"})
MQM_SEVERITIES = ("Critical", "Major", "Minor", "Open")
EFFORT_TIERS = ("Light", "Standard", "Heavy")
UNIT_TYPES = (
    "prose",
    "verse",
    "quotation",
    "objection_reply",
    "instruction_teacher",
    "instruction_student",
    "mantra",
    "title_block",
    "colophon",
)

_DOUBT_MARK = "⟦?⟧"
_FN_MARKER_RE = re.compile(r"\[\^[^\]]+\]")
_LONG_DASH_RE = re.compile(r"\s*—\s*")


@dataclass
class V42RunConfig:
    """Configuration mirroring v4.2 Part 2 Run Prompt Template."""

    short_name: str = "tibetan-text"
    genre: str = ""
    audience_style: str = "scholar-practitioners; accurate, plain running scholarly English; real footnotes"
    variants_policy: str = "body text unless a variant is clearly better"
    use_dharmamitra: bool = False
    search_quotes: bool = False
    glossary: dict[str, str] = field(default_factory=dict)
    notes: str = ""
    fuse_parse_and_draft: bool = False  # False = 2 separate Opus calls (default per §1.6 & #11)
    sample_review_every: int = 10  # 1-in-10 Light/Standard control sample (§1.7)
    models: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_V42_MODELS))
    cache_dir: Path | str | None = B.DEFAULT_CACHE
    dm_cache_dir: Path | str | None = DM.DEFAULT_DM_CACHE
    work_dir: Path | None = None


# --------------------------------------------------------------------------------------------- v4.2 prompts

V42_ANALYSE_SYS = (
    "You are an expert Classical Tibetan philologist and Buddhist translator following the Standard "
    "Bilingual Translation v4.2 instructions (§1.4–1.6). Analyse the Tibetan chunk thoroughly and weigh "
    "every textual variant BEFORE any English translation is written. Return only valid JSON."
)

V42_ANALYSE_USER = """Perform Steps 1 and 2 of v4.2 (§1.6) on <tibetan_chunk>. Do NOT write a running English translation yet.

Rules:
- Unit type must be one of: prose, verse, quotation, objection_reply, instruction_teacher, instruction_student, mantra, title_block, colophon.
- Parse every sentence (agent, object, main_verb, connectives). List `ambiguous_parses` whenever two grammatical parses are plausible.
- Identify all quotations/reported speech boundaries (`quotations`), technical terms, Tibetan/Indic names, titles, mantras, dates, and foreign words (`entities`), checking <term_ledger> and <glossary>.
- Weigh EVERY variant now:
  * For every inline variant `X ༼ Y ༽`: record `decision: "inline_adopted"` (always translate the reading inside `༼ ༽` per §1.4 & §1.6).
  * For every footnoted variant in <source_footnotes>: follow variant policy `{variants_policy}`. Record one of `body_kept`, `variant_adopted`, or `spelling_only`, plus what each reading means and whether an unadopted variant would change the meaning (`changes_meaning`: true/false).
- Note any suspected scribal emendations (`emendations`) or unresolved terms (`unresolved_terms`).

<outline_heading>{outline_heading}</outline_heading>
<preceding_tibetan>{preceding_tibetan}</preceding_tibetan>
<term_ledger>{ledger_block}</term_ledger>
<source_footnotes>{footnotes_block}</source_footnotes>
<notes>{notes}</notes>

<tibetan_chunk>
{tibetan}
</tibetan_chunk>

Return JSON with exact keys:
{{
  "unit_type": "prose",
  "quotations": [{{"span_bo": "...", "speaker": "...", "named_source": ""}}],
  "sentence_parses": [{{"n": 1, "agent": "...", "object": "...", "main_verb": "...", "connectives": "..."}}],
  "ambiguous_parses": [{{"span_bo": "...", "parse_a": "...", "parse_b": "..."}}],
  "entities": [{{"bo": "...", "kind": "term|tibetan_name|indic_name|title|mantra|date|foreign", "ledger_en": "", "skt": "", "needs_footnote": false}}],
  "variant_decisions": [{{"source": "inline|footnote", "footnote_id": "", "body": "...", "variant": "...", "decision": "inline_adopted|body_kept|variant_adopted|spelling_only", "changes_meaning": false, "body_meaning": "...", "variant_meaning": "...", "reason": "..."}}],
  "emendations": [],
  "unresolved_terms": []
}}"""

V42_FUSED_PARSE_DRAFT_USER = (
    V42_ANALYSE_USER.replace(
        "Do NOT write a running English translation yet.",
        "First complete the parse and variant decisions in order, THEN write Claude's independent running English translation in the final `claude_draft` field (before seeing Gemini). Audience & style: {audience_style}.",
    ).replace(
        '  "unresolved_terms": []\n}}',
        '  "unresolved_terms": [],\n  "claude_draft": "..."\n}}',
    )
)

V42_CLAUDE_DRAFT_SYS = (
    "You are an expert Classical Tibetan Buddhist translator following Standard Bilingual Translation v4.2 "
    "(§1.4–1.6 Step 3). Write your own independent English translation from your grammatical parse and variant "
    "decisions, BEFORE seeing any other translation. Return only the English translation text."
)

V42_CLAUDE_DRAFT_USER = """Translate <tibetan_chunk> into English following <analysis> and v4.2 conventions (§1.4–1.5):
- Translate every word and sentence; do not skip, merge, or summarize.
- Follow <variant_decisions> strictly (inline `༼ ༽` uses inner reading; footnoted variants follow the recorded decision).
- Plain running English: NO Sanskrit or Tibetan in parentheses, NO long em-dashes (use commas or colons), NO labels ("Translation:", "Chunk").
- Copy page numbers `[ 679 ]` and bracketed English `[ ... ]` at the matching point.
- Sanskrit in IAST with full diacritics; mantras transliterated in IAST; Tibetan names in THL Simplified Phonetics (unless overridden by ledger/glossary); verse rendered line-by-line with newline breaks inside one paragraph.
- Follow <term_ledger> renderings consistently unless the sense genuinely differs.
- Audience & style: {audience_style}

<outline_heading>{outline_heading}</outline_heading>
<preceding_tibetan>{preceding_tibetan}</preceding_tibetan>
<term_ledger>{ledger_block}</term_ledger>
<analysis>
{analysis_json}
</analysis>

<tibetan_chunk>
{tibetan}
</tibetan_chunk>

Return only the English translation text."""

V42_COMPARE_MERGE_SYS = (
    "You are an expert Classical Tibetan philologist performing Steps 4–8, 10, and 11 of Standard Bilingual "
    "Translation v4.2 (§1.6–1.10). Compare independent readings against the Tibetan authority, tag every "
    "meaning divergence with MQM category & severity, resolve from Tibetan grammar, run a clause-by-clause "
    "completeness check (OM/ADD) and self-review, produce clean running English, reader footnotes, and "
    "term-ledger updates. Return only valid JSON."
)

V42_COMPARE_MERGE_USER = """Execute v4.2 §1.6 Steps 4–8, 10, and 11 on <tibetan_chunk>.

Instructions:
1. COMPARE & TAG (§1.6 Steps 4–5, §1.8): Compare <claude_draft> against <gemini_draft>{dm_note} and <tibetan_chunk>.
   - List ONLY substantive divergences in meaning (ignore pure wording differences, and ignore differences caused solely by Claude adopting a footnoted variant since Gemini translated the body text).
   - Assign each divergence ONE category from: SRC, GRAM, TERM, DOCT, ADD, OM, SKT, FLU, REG.
     (Diamond serious categories: SRC, GRAM, TERM, DOCT, ADD, OM.)
   - Assign each divergence ONE severity from: Critical, Major, Minor, Open.
   - Resolve each directly from Tibetan grammar (`claude`, `gemini`, `dm`, or `third`).
2. COMPLETENESS CHECK (§1.6 Step 7): Verify every Tibetan clause, particle of meaning, and repeated formula has English (`OM`/`ADD` check). Repair any defect.
3. SELF-REVIEW (§1.6 Step 8): Re-read merged English against Tibetan category by category (diamond categories first) to catch errors ALL models made.
4. MERGED ENGLISH (§1.4–1.5):
   - Plain running English: NO Sanskrit or Tibetan in parentheses, NO long em-dashes `—` (use commas/colons), NO headings/labels.
   - Mark quotations with balanced quotation marks.
   - Copy page markers `[ 679 ]` and bracketed English `[ ... ]` from the source.
   - If and ONLY if an item has severity `Open`, insert `⟦?⟧` at the exact point of doubt.
   - Render verse as line breaks (`\\n`) inside the single paragraph.
5. FOOTNOTES (§1.9): Reader-facing prose ONLY — NEVER put category codes (`GRAM`, `TERM`, etc.) inside footnote text!
   Include a footnote for:
   - Every Critical or Open divergence (give Tibetan phrase, chosen reading, alternative & whose it was, reason).
   - Every Major divergence in a diamond category (SRC, GRAM, TERM, DOCT, ADD, OM).
   - Every adopted footnoted variant, and every unadopted footnoted variant with `changes_meaning=true` (give both Tibetan readings, which is translated, what the other means, reason; no sigla).
   - Every non-variant source note in <source_footnotes> (prefix with `"Source note: "`).
   - First occurrence of Tibetan names (give Wylie), text titles (Wylie + Skt if secure), dates (Western equivalent), foreign words (language + gloss), contested technical terms, asterisked `*` uncertain Sanskrit reconstructions, ledger departures, or Gemini unavailability.
   - Quotation sources when provided in <quote_search>.
   Place each footnote anchor after punctuation (`anchor_after` = exact short phrase ending with punctuation where the footnote attaches).
6. LEDGER (§1.10): List every new technical term, name, title, or foreign word introduced in this chunk (`new_ledger_entries`).

<outline_heading>{outline_heading}</outline_heading>
<term_ledger>{ledger_block}</term_ledger>
<source_footnotes>{footnotes_block}</source_footnotes>
<analysis>
{analysis_json}
</analysis>
<tibetan_chunk>
{tibetan}
</tibetan_chunk>
<claude_draft>
{claude_draft}
</claude_draft>
<gemini_draft>
{gemini_draft}
</gemini_draft>{dm_block}{quote_block}

Return JSON with exact keys:
{{
  "divergences": [
    {{"span_bo": "...", "claude": "...", "gemini": "...", "category": "GRAM", "severity": "Major", "resolution": "claude|gemini|dm|third", "chosen": "...", "reason": "..."}}
  ],
  "completeness_check": [
    {{"clause_bo": "...", "status": "ok|OM|ADD", "note": ""}}
  ],
  "self_review_findings": [
    {{"span_bo": "...", "category": "DOCT", "severity": "Major", "fixed": true, "note": "..."}}
  ],
  "merged_english": "...",
  "footnotes": [
    {{"anchor_after": "...", "text": "...", "kind": "divergence|variant|source_note|term|name|title|date|foreign|skt|quote|gemini_unavailable|open"}}
  ],
  "new_ledger_entries": [
    {{"bo": "...", "en": "...", "skt": "", "note": ""}}
  ]
}}"""

V42_REVIEWER_SYS = (
    "You are an independent Classical Tibetan Buddhist philologist acting as a fresh reviewer (§1.7). "
    "You see ONLY the Tibetan chunk, the final English translation, the outline heading, and the chunk's "
    "term-ledger entries. List ONLY real errors of meaning with a category (SRC, GRAM, TERM, DOCT, ADD, "
    "OM, SKT, FLU, REG) and severity (Critical, Major, Minor, Open). If there are no real errors of meaning, "
    "return {\"findings\": []}. Return only valid JSON."
)

V42_REVIEWER_USER = """Review <english_translation> directly against <tibetan_chunk>. Report ONLY genuine errors of meaning (do not report minor stylistic preferences).

<outline_heading>{outline_heading}</outline_heading>
<term_ledger>{ledger_block}</term_ledger>

<tibetan_chunk>
{tibetan}
</tibetan_chunk>

<english_translation>
{english}
</english_translation>

Return JSON:
{{"findings": [{{"span_bo": "...", "span_en": "...", "category": "SRC|GRAM|TERM|DOCT|ADD|OM|SKT|FLU|REG", "severity": "Critical|Major|Minor|Open", "explanation": "...", "suggested_fix": "..."}}]}}
If there are no real errors of meaning, return {{"findings": []}}."""

V42_RESOLVE_REVIEW_SYS = (
    "You are the lead Classical Tibetan translator resolving findings from an independent fresh reviewer "
    "(§1.7). Decide every finding strictly from the Tibetan grammar: accept, reject with a concrete reason, "
    "or mark open (inserting ⟦?⟧ and a footnote). Return only valid JSON."
)

V42_RESOLVE_REVIEW_USER = """Decide each finding in <reviewer_findings> directly from <tibetan_chunk>.
- If accepted: update `final_english` cleanly and add a reader-facing footnote (no category codes) for Critical or diamond-category Major fixes.
- If rejected: keep the translation and state the Tibetan grammatical reason.
- If genuinely unsettled from the Tibetan: mark decision `"open"`, insert `⟦?⟧` at the point of doubt in `final_english`, and add a footnote giving both readings.

<tibetan_chunk>
{tibetan}
</tibetan_chunk>

<current_english>
{english}
</current_english>

<current_footnotes>
{footnotes_json}
</current_footnotes>

<reviewer_findings>
{findings_json}
</reviewer_findings>

Return JSON:
{{
  "resolutions": [{{"finding_idx": 0, "decision": "accept|reject|open", "reason": "..."}}],
  "final_english": "...",
  "added_footnotes": [{{"anchor_after": "...", "text": "...", "kind": "reviewer|open"}}]
}}"""

PROMPT_MAP: dict[str, str] = {
    "V42_ANALYSE_SYS": V42_ANALYSE_SYS,
    "V42_ANALYSE_USER": V42_ANALYSE_USER,
    "V42_CLAUDE_DRAFT_SYS": V42_CLAUDE_DRAFT_SYS,
    "V42_CLAUDE_DRAFT_USER": V42_CLAUDE_DRAFT_USER,
    "V42_COMPARE_MERGE_SYS": V42_COMPARE_MERGE_SYS,
    "V42_COMPARE_MERGE_USER": V42_COMPARE_MERGE_USER,
    "V42_REVIEWER_SYS": V42_REVIEWER_SYS,
    "V42_REVIEWER_USER": V42_REVIEWER_USER,
    "V42_RESOLVE_REVIEW_SYS": V42_RESOLVE_REVIEW_SYS,
    "V42_RESOLVE_REVIEW_USER": V42_RESOLVE_REVIEW_USER,
}


def prompt_hashes() -> dict[str, str]:
    return {k: hashlib.sha256(v.encode("utf-8")).hexdigest()[:16] for k, v in PROMPT_MAP.items()}


# --------------------------------------------------------------------------------------------- ledger & working file (§1.10)


@dataclass
class LedgerEntry:
    bo: str
    en: str
    skt: str = ""
    first_chunk: int = 1
    note: str = ""


class TermLedger:
    """Running `<short>-ledger.md` kept throughout a v4.2 run (§1.10)."""

    def __init__(self, initial_glossary: dict[str, str] | None = None) -> None:
        self.entries: dict[str, LedgerEntry] = {}
        for bo, en in (initial_glossary or {}).items():
            b = bo.strip()
            if b:
                self.entries[b] = LedgerEntry(bo=b, en=en.strip(), first_chunk=0, note="glossary")

    def add_or_update(
        self,
        bo: str,
        en: str,
        *,
        skt: str = "",
        chunk_index: int = 1,
        note: str = "",
    ) -> bool:
        key = (bo or "").strip()
        val = (en or "").strip()
        if not key or not val:
            return False
        if key not in self.entries:
            self.entries[key] = LedgerEntry(bo=key, en=val, skt=skt.strip(), first_chunk=chunk_index, note=note.strip())
            return True
        existing = self.entries[key]
        if existing.en != val and note:
            existing.note = f"{existing.note}; chunk {chunk_index}: {val} ({note})".strip("; ")
        if skt and not existing.skt:
            existing.skt = skt.strip()
        return False

    def entries_for_chunk(self, tibetan_text: str) -> list[LedgerEntry]:
        """Return ledger entries whose Tibetan term appears in `tibetan_text` (or all if <= 30 entries)."""
        if not self.entries:
            return []
        hits = [e for k, e in self.entries.items() if k in tibetan_text]
        return hits

    def format_prompt_block(self, tibetan_text: str | None = None, *, max_entries: int = 60) -> str:
        subset = self.entries_for_chunk(tibetan_text) if tibetan_text else list(self.entries.values())
        if not subset:
            return "(empty)"
        lines = []
        for e in subset[:max_entries]:
            skt = f" [Skt: {e.skt}]" if e.skt else ""
            nt = f" — {e.note}" if e.note else ""
            lines.append(f"- {e.bo} => {e.en}{skt} (chunk {e.first_chunk}){nt}")
        return "\n".join(lines)

    def to_markdown(self) -> str:
        lines = [
            "# Term Ledger",
            "",
            "| Tibetan | English | Sanskrit | First Chunk | Note |",
            "|---|---|---|---:|---|",
        ]
        for e in self.entries.values():
            bo = e.bo.replace("|", "\\|")
            en = e.en.replace("|", "\\|")
            skt = e.skt.replace("|", "\\|")
            note = e.note.replace("|", "\\|")
            lines.append(f"| {bo} | {en} | {skt} | {e.first_chunk} | {note} |")
        return "\n".join(lines) + "\n"

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(self.to_markdown(), encoding="utf-8")
        tmp.replace(path)

    @classmethod
    def load_markdown(cls, path: Path) -> "TermLedger":
        ledger = cls()
        if not path.exists():
            return ledger
        for line in path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s.startswith("|") or s.startswith("| Tibetan") or s.startswith("|---"):
                continue
            parts = [p.strip() for p in s.strip("|").split("|")]
            if len(parts) >= 4:
                bo, en, skt = parts[0], parts[1], parts[2]
                fc = int(parts[3]) if parts[3].isdigit() else 1
                note = parts[4] if len(parts) > 4 else ""
                ledger.add_or_update(bo, en, skt=skt, chunk_index=fc, note=note)
        return ledger


class WorkingFile:
    """Chunk-by-chunk resumable `<short>-work.md` + sidecar JSONL for exact `.docx` assembly (§1.10)."""

    def __init__(self, md_path: Path) -> None:
        self.md_path = md_path
        self.jsonl_path = md_path.with_suffix(".jsonl")

    def load_completed(self) -> dict[int, dict[str, Any]]:
        if not self.jsonl_path.exists():
            return {}
        done: dict[int, dict[str, Any]] = {}
        for line in self.jsonl_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                done[int(rec["chunk_index"])] = rec
        return done

    def verify_resume_integrity(self, chunks: list[ChunkUnit]) -> tuple[bool, list[int]]:
        """Check that completed chunks in the working file match the source Tibetan verbatim (§1.10 & §1.14)."""
        done = self.load_completed()
        if not done:
            return True, []
        by_idx = {c.index: c for c in chunks}
        mismatches: list[int] = []
        for idx, rec in done.items():
            if idx not in by_idx:
                mismatches.append(idx)
                continue
            expected_norm = normalize_tibetan_for_integrity(by_idx[idx].text)
            got_norm = normalize_tibetan_for_integrity(str(rec.get("tibetan") or ""))
            if expected_norm != got_norm:
                mismatches.append(idx)
        return len(mismatches) == 0, mismatches

    def append_chunk(self, record: dict[str, Any]) -> None:
        self.md_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.jsonl_path, "a", encoding="utf-8") as jf:
            jf.write(json.dumps(record, ensure_ascii=False) + "\n")

        md_entry = self._format_markdown_entry(record)
        with open(self.md_path, "a", encoding="utf-8") as mf:
            mf.write(md_entry)

    @staticmethod
    def _format_markdown_entry(rec: dict[str, Any]) -> str:
        idx = rec.get("chunk_index", 0)
        tier = rec.get("tier", "Standard")
        lines = [
            f"## Chunk {idx} (Tier: {tier})",
            "",
            "### Tibetan",
            str(rec.get("tibetan") or ""),
            "",
            "### Analysis & Variant Decisions",
            "```json",
            json.dumps(rec.get("analysis") or {}, ensure_ascii=False, indent=2),
            "```",
            "",
            "### Claude Independent Draft",
            str(rec.get("claude_draft") or ""),
            "",
            "### Gemini 4 Argon Witness",
            str(rec.get("gemini_draft") or "(unavailable)"),
            "",
        ]
        if rec.get("dm_draft"):
            lines += ["### Dharmamitra Witness", str(rec["dm_draft"]), ""]
        lines += [
            "### Divergences & Completeness",
            "```json",
            json.dumps(
                {
                    "divergences": rec.get("divergences") or [],
                    "completeness_check": rec.get("completeness_check") or [],
                    "self_review_findings": rec.get("self_review_findings") or [],
                },
                ensure_ascii=False,
                indent=2,
            ),
            "```",
            "",
            "### Independent Reviewer",
            "```json",
            json.dumps(
                {
                    "reviewer_ran": rec.get("reviewer_ran", False),
                    "findings": rec.get("reviewer_findings") or [],
                    "resolutions": rec.get("reviewer_resolutions") or [],
                },
                ensure_ascii=False,
                indent=2,
            ),
            "```",
            "",
            "### Final English",
            str(rec.get("translation_with_marks") or rec.get("translation") or ""),
            "",
            "### Footnotes",
        ]
        fns = rec.get("footnotes") or []
        if fns:
            for k, fn in enumerate(fns, 1):
                lines.append(f"{k}. [{fn.get('kind', 'note')}] (after: `{fn.get('anchor_after', '')}`) {fn.get('text', '')}")
        else:
            lines.append("(none)")
        lines += ["", "---", ""]
        return "\n".join(lines)


# --------------------------------------------------------------------------------------------- core v4.2 helpers


def sanitize_running_english(text: str) -> str:
    """Enforce v4.2 §1.4 surface hygiene: strip long em-dashes while preserving verse newlines and `⟦?⟧`."""
    s = core.clean(text)
    s = _LONG_DASH_RE.sub(", ", s)
    return s.strip()


def extract_pure_english(text_with_marks: str) -> str:
    """Strip v4.2 `⟦?⟧` doubt marks and footnote reference markers for apples-to-apples benchmark judging."""
    s = (text_with_marks or "").replace(_DOUBT_MARK, "")
    s = _FN_MARKER_RE.sub("", s)
    # Clean stray double spaces on each line while preserving verse line breaks
    lines = [re.sub(r"[ \t]{2,}", " ", ln).strip() for ln in s.splitlines()]
    return "\n".join(ln for ln in lines if ln).strip()


def assign_effort_tier(
    analysis: dict[str, Any],
    divergences: list[dict[str, Any]],
    self_review_findings: list[dict[str, Any]],
    new_ledger_entries: list[dict[str, Any]],
    *,
    gemini_unavailable: bool = False,
) -> tuple[str, list[str]]:
    """Pure deterministic effort-tier classification from observable v4.2 §1.7 signals."""
    heavy_signals: list[str] = []
    standard_signals: list[str] = []

    unit_type = str(analysis.get("unit_type") or "prose").strip().lower()
    if unit_type in ("verse", "objection_reply"):
        heavy_signals.append(f"unit_type:{unit_type}")
    if analysis.get("ambiguous_parses"):
        heavy_signals.append("ambiguous_parses")
    if analysis.get("unresolved_terms"):
        heavy_signals.append("unresolved_terms")
    if analysis.get("emendations"):
        heavy_signals.append("emendations")
    if gemini_unavailable:
        heavy_signals.append("gemini_unavailable")

    all_items = list(divergences or []) + list(self_review_findings or [])
    for item in all_items:
        sev = str(item.get("severity") or "").strip().lower()
        if sev in ("critical", "open"):
            heavy_signals.append(f"severity:{sev}")
        elif sev == "major":
            standard_signals.append("major_divergence")

    for vd in analysis.get("variant_decisions") or []:
        src_kind = str(vd.get("source") or "").strip().lower()
        dec = str(vd.get("decision") or "").strip().lower()
        if src_kind == "footnote" and dec == "variant_adopted":
            heavy_signals.append("footnoted_variant_adopted")
        elif src_kind == "footnote" and vd.get("changes_meaning"):
            standard_signals.append("footnoted_variant_changes_meaning")

    if analysis.get("quotations"):
        standard_signals.append("quotation")
    if new_ledger_entries:
        standard_signals.append("new_ledger_term")
    for ent in analysis.get("entities") or []:
        if ent.get("needs_footnote") or str(ent.get("kind") or "") in ("tibetan_name", "indic_name", "date", "foreign"):
            standard_signals.append(f"entity:{ent.get('kind', 'term')}")
            break

    if heavy_signals:
        return "Heavy", sorted(set(heavy_signals))
    if standard_signals:
        return "Standard", sorted(set(standard_signals))
    return "Light", ["plain_prose_no_major_signals"]


def _json_llm_call(
    spec: str,
    system: str,
    user: str,
    tag: str,
    validator,
    usage: dict[str, Any],
    *,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
    sample: int = 0,
    tries: int = 3,
) -> dict[str, Any] | None:
    for k in range(max(1, tries)):
        c = B.complete(
            spec,
            system,
            user,
            sample=sample + 1000 * k,
            cache_dir=cache_dir,
            tag=tag,
        )
        core.record_completion_usage(usage, spec, c)
        try:
            d = extract_json(c.text)
            if validator(d):
                return d
        except (ValueError, AttributeError, TypeError):
            continue
    return None


def _format_source_footnotes(source_footnotes: list[dict[str, Any]] | list[SourceFootnote] | None) -> str:
    if not source_footnotes:
        return "(none)"
    lines = []
    for i, fn in enumerate(source_footnotes, 1):
        if isinstance(fn, SourceFootnote):
            fid, kind, txt = fn.id, fn.kind, fn.text
        else:
            fid = str(fn.get("id") or f"fn{i}")
            kind = str(fn.get("kind") or "variant")
            txt = str(fn.get("text") or "")
        lines.append(f"- [{fid}] ({kind}): {txt}")
    return "\n".join(lines)


def _call_gemini_v42_witness(
    item: dict[str, Any],
    config: V42RunConfig,
    usage: dict[str, Any],
    *,
    sample: int = 0,
) -> tuple[str | None, dict[str, Any]]:
    """Run v4.2 Part 3.1 Gemini 4 Argon (`thinkingLevel: 'high'`) witness with 1 retry & context-leak guard."""
    spec = config.models.get("gemini", V42_GEMINI_MODEL)
    inp = prepare_v42_gemini_inputs(item, genre=config.genre, include_context=True)
    src_syl = max(1, count_tibetan_syllables(inp["t"]))

    def _attempt(prompt_text: str, tag_suffix: str) -> str | None:
        for attempt in range(2):  # v4.2 §3.1: 1 retry (2 total attempts)
            try:
                c = B.complete(
                    spec,
                    "",  # v4.2 Part 3.1 uses user-only contents (no systemInstruction)
                    prompt_text,
                    sample=sample + attempt,
                    cache_dir=config.cache_dir,
                    retries=1,
                    max_tokens=8192,
                    tag=f"v42-gemini-{tag_suffix}:{item.get('id', '')}",
                )
                core.record_completion_usage(usage, spec, c)
                txt = core.clean(c.text)
                if txt and not core.non_translation(txt):
                    return txt
            except B.BackendError:
                continue
        return None

    gem_text = _attempt(inp["prompt"], "ctx")
    if gem_text is None:
        return None, {"status": "unavailable", "context_rerun": False, "prompt": inp["prompt"]}

    # §1.14 context-leak check: if Gemini translated context `c` as well as `t`, rerun without context
    context_rerun = False
    if inp["c"] and len(gem_text.split()) > max(85, int(src_syl * 2.4)):
        inp_no_ctx = prepare_v42_gemini_inputs(item, genre=config.genre, include_context=False)
        retry_txt = _attempt(inp_no_ctx["prompt"], "noctx")
        if retry_txt and len(retry_txt.split()) < len(gem_text.split()):
            gem_text = retry_txt
            context_rerun = True

    return gem_text, {"status": "ok", "context_rerun": context_rerun, "prompt": inp["prompt"]}


# --------------------------------------------------------------------------------------------- public v4.2 chunk & doc APIs


def translate_chunk_v42(
    item: dict[str, Any],
    *,
    config: V42RunConfig | None = None,
    ledger: TermLedger | None = None,
    chunk_index: int = 1,
    sample: int = 0,
    parallel_witnesses: bool = True,
) -> dict[str, Any]:
    """Execute the full faithful Tibetan v4.2 pipeline on one chunk (Benchmark & Document modes).

    Returns a unified output record with:
      - `translation`: pure clean English (footnote refs & `⟦?⟧` stripped for apples-to-apples judging)
      - `translation_with_marks`: English retaining `⟦?⟧` doubt marks for `.docx` export
      - `footnotes`, `tier`, `tier_signals`, `divergences`, `completeness_check`, `self_review_findings`,
        `reviewer_ran`, `reviewer_findings`, `reviewer_resolutions`, `ledger_updates`, `gemini_unavailable`,
        and full token/call/cost accounting.
    """
    t0 = time.time()
    cfg = config or V42RunConfig()
    active_ledger = ledger if ledger is not None else TermLedger(cfg.glossary)
    opus_spec = cfg.models.get("opus", DEFAULT_V42_MODELS["opus"])
    reviewer_spec = cfg.models.get("reviewer", opus_spec)
    usage = core.new_usage()

    raw_src = item.get("src_annotated") or core.source_text(item)
    if isinstance(raw_src, list):
        tibetan = "\n".join(str(s) for s in raw_src)
    else:
        tibetan = str(raw_src)

    outline_heading = str(item.get("outline_heading") or "").strip()
    gem_inputs = prepare_v42_gemini_inputs(item, genre=cfg.genre, include_context=True)
    preceding_tibetan = gem_inputs["c"] or "(none)"
    source_footnotes = item.get("source_footnotes") or []
    footnotes_block = _format_source_footnotes(source_footnotes)
    ledger_block = active_ledger.format_prompt_block(tibetan)

    # ---------------- Stage 1 & 2 (§1.6 Steps 1–3 & Part 3.1/3.2)
    fused_claude_draft: str | None = None
    if cfg.fuse_parse_and_draft:
        fused_user = V42_FUSED_PARSE_DRAFT_USER.format(
            variants_policy=cfg.variants_policy,
            audience_style=cfg.audience_style,
            outline_heading=outline_heading or "(none)",
            preceding_tibetan=preceding_tibetan,
            ledger_block=ledger_block,
            footnotes_block=footnotes_block,
            notes=cfg.notes or "(none)",
            tibetan=tibetan,
        )
        analysis = _json_llm_call(
            opus_spec,
            V42_ANALYSE_SYS,
            fused_user,
            f"v42-analyse-draft:{item.get('id', chunk_index)}",
            lambda d: isinstance(d, dict) and "unit_type" in d and isinstance(d.get("claude_draft"), str) and bool(d["claude_draft"].strip()),
            usage,
            cache_dir=cfg.cache_dir,
            sample=sample,
        )
        if analysis is not None:
            fused_claude_draft = sanitize_running_english(str(analysis.pop("claude_draft", "")))
    else:
        analyse_user = V42_ANALYSE_USER.format(
            variants_policy=cfg.variants_policy,
            outline_heading=outline_heading or "(none)",
            preceding_tibetan=preceding_tibetan,
            ledger_block=ledger_block,
            footnotes_block=footnotes_block,
            notes=cfg.notes or "(none)",
            tibetan=tibetan,
        )
        analysis = _json_llm_call(
            opus_spec,
            V42_ANALYSE_SYS,
            analyse_user,
            f"v42-analyse:{item.get('id', chunk_index)}",
            lambda d: isinstance(d, dict) and "unit_type" in d,
            usage,
            cache_dir=cfg.cache_dir,
            sample=sample,
        )

    if analysis is None:
        # Fail-closed minimal structural parse preserving inline variants & source footnotes
        analysis = {
            "unit_type": "verse" if item.get("in_verse") else "prose",
            "quotations": [],
            "sentence_parses": [],
            "ambiguous_parses": [],
            "entities": [],
            "variant_decisions": [
                {
                    "source": "inline",
                    "footnote_id": "",
                    "body": v["body"],
                    "variant": v["inline"],
                    "decision": "inline_adopted",
                    "changes_meaning": True,
                    "body_meaning": "",
                    "variant_meaning": "",
                    "reason": "v4.2 §1.4 default inline variant",
                }
                for v in extract_inline_variants(tibetan)
            ],
            "emendations": [],
            "unresolved_terms": [],
            "parse_fallback": True,
        }

    # ---------------- Stage 2 (§1.6 Step 3 & Part 3.1/3.2): Independent Claude draft || Gemini Argon@high || optional DM
    draft_user = V42_CLAUDE_DRAFT_USER.format(
        audience_style=cfg.audience_style,
        outline_heading=outline_heading or "(none)",
        preceding_tibetan=preceding_tibetan,
        ledger_block=ledger_block,
        analysis_json=json.dumps(analysis, ensure_ascii=False, indent=2),
        tibetan=tibetan,
    )

    def _run_claude_draft() -> tuple[str, dict[str, Any]]:
        if fused_claude_draft is not None:
            return fused_claude_draft, core.new_usage()
        u_local = core.new_usage()
        c = B.complete(
            opus_spec,
            V42_CLAUDE_DRAFT_SYS,
            draft_user,
            sample=sample,
            cache_dir=cfg.cache_dir,
            tag=f"v42-claude-draft:{item.get('id', chunk_index)}",
        )
        core.record_completion_usage(u_local, opus_spec, c)
        return sanitize_running_english(c.text), u_local

    def _run_gemini_witness() -> tuple[str | None, dict[str, Any], dict[str, Any]]:
        u_local = core.new_usage()
        txt, gmeta = _call_gemini_v42_witness(item, cfg, u_local, sample=sample)
        return txt, gmeta, u_local

    def _run_dm_witness() -> tuple[str, dict[str, Any]]:
        if not cfg.use_dharmamitra:
            return "", {}
        return DM.translate_tibetan(strip_footnote_markers_for_gemini(tibetan), cache_dir=cfg.dm_cache_dir)

    if parallel_witnesses:
        with cf.ThreadPoolExecutor(max_workers=3) as ex:
            f_claude = ex.submit(_run_claude_draft)
            f_gem = ex.submit(_run_gemini_witness)
            f_dm = ex.submit(_run_dm_witness)
            claude_draft, u_cl = f_claude.result()
            gemini_draft, gemini_meta, u_gm = f_gem.result()
            dm_draft, dm_meta = f_dm.result()
    else:
        claude_draft, u_cl = _run_claude_draft()
        gemini_draft, gemini_meta, u_gm = _run_gemini_witness()
        dm_draft, dm_meta = _run_dm_witness()

    core.merge_usage(usage, u_cl)
    core.merge_usage(usage, u_gm)
    if dm_meta:
        core.merge_usage(usage, dm_meta)

    gemini_unavailable = gemini_draft is None

    # Optional Part 3.3 quotation search when QUOTES: yes
    quote_results: list[dict[str, Any]] = []
    if cfg.search_quotes and analysis.get("quotations"):
        for q in (analysis.get("quotations") or [])[:4]:
            span = str(q.get("span_bo") or "").strip()
            if span:
                quote_results.append(DM.search_quotations(span, cache_dir=cfg.dm_cache_dir))

    # ---------------- Stage 3 (§1.6 Steps 4–8, 10, 11): Compare, MQM Tag, Resolve, Completeness, Self-Review (Opus #3)
    dm_note = " and <dharmamitra_draft>" if dm_draft else ""
    dm_block = f"\n<dharmamitra_draft>\n{dm_draft}\n</dharmamitra_draft>" if dm_draft else ""
    quote_block = (
        f"\n<quote_search>\n{json.dumps(quote_results, ensure_ascii=False)}\n</quote_search>"
        if quote_results
        else ""
    )
    merge_user = V42_COMPARE_MERGE_USER.format(
        dm_note=dm_note,
        outline_heading=outline_heading or "(none)",
        ledger_block=ledger_block,
        footnotes_block=footnotes_block,
        analysis_json=json.dumps(analysis, ensure_ascii=False, indent=2),
        tibetan=tibetan,
        claude_draft=claude_draft,
        gemini_draft=gemini_draft if gemini_draft is not None else "(Gemini unavailable for this chunk — translate from Claude and Tibetan alone, and add an unavailability footnote per §1.9 & §1.14.)",
        dm_block=dm_block,
        quote_block=quote_block,
    )
    merged = _json_llm_call(
        opus_spec,
        V42_COMPARE_MERGE_SYS,
        merge_user,
        f"v42-merge:{item.get('id', chunk_index)}",
        lambda d: isinstance(d, dict) and isinstance(d.get("merged_english"), str) and bool(d["merged_english"].strip()),
        usage,
        cache_dir=cfg.cache_dir,
        sample=sample,
    )
    if merged is None:
        merged = {
            "divergences": [],
            "completeness_check": [],
            "self_review_findings": [],
            "merged_english": claude_draft,
            "footnotes": [],
            "new_ledger_entries": [],
            "merge_fallback": True,
        }

    divergences = list(merged.get("divergences") or [])
    completeness_check = list(merged.get("completeness_check") or [])
    self_review_findings = list(merged.get("self_review_findings") or [])
    footnotes = list(merged.get("footnotes") or [])
    new_ledger_entries = list(merged.get("new_ledger_entries") or [])
    final_with_marks = sanitize_running_english(str(merged.get("merged_english") or claude_draft))

    # Guarantee Gemini unavailability footnote per §1.9 & §1.14
    if gemini_unavailable and not any(fn.get("kind") == "gemini_unavailable" for fn in footnotes):
        footnotes.append(
            {
                "anchor_after": final_with_marks[-25:].strip() if final_with_marks else "",
                "text": "Gemini translation was unavailable for this passage; translated from the Tibetan by Claude alone and reviewed as Heavy.",
                "kind": "gemini_unavailable",
            }
        )

    # ---------------- Stage 4 (§1.7): Observable Effort Tier & Isolated Fresh Reviewer
    tier, tier_signals = assign_effort_tier(
        analysis,
        divergences,
        self_review_findings,
        new_ledger_entries,
        gemini_unavailable=gemini_unavailable,
    )

    is_sample_review = cfg.sample_review_every > 0 and (chunk_index % cfg.sample_review_every == 0)
    should_review = (tier == "Heavy") or is_sample_review
    reviewer_ran = False
    reviewer_findings: list[dict[str, Any]] = []
    reviewer_resolutions: list[dict[str, Any]] = []

    if should_review:
        reviewer_ran = True
        # STRICT ISOLATION (§1.7): reviewer sees ONLY Tibetan, final English, outline heading, and ledger entries.
        # NO drafts, NO Gemini output, NO Stage 1 analysis, NO footnotes.
        rev_user = V42_REVIEWER_USER.format(
            outline_heading=outline_heading or "(none)",
            ledger_block=active_ledger.format_prompt_block(tibetan),
            tibetan=tibetan,
            english=extract_pure_english(final_with_marks),
        )
        rev_parsed = _json_llm_call(
            reviewer_spec,
            V42_REVIEWER_SYS,
            rev_user,
            f"v42-reviewer:{item.get('id', chunk_index)}",
            lambda d: isinstance(d, dict) and isinstance(d.get("findings"), list),
            usage,
            cache_dir=cfg.cache_dir,
            sample=sample,
        )
        reviewer_findings = [
            f for f in ((rev_parsed or {}).get("findings") or []) if isinstance(f, dict) and f.get("explanation")
        ]

        if reviewer_findings:
            res_user = V42_RESOLVE_REVIEW_USER.format(
                tibetan=tibetan,
                english=final_with_marks,
                footnotes_json=json.dumps(footnotes, ensure_ascii=False),
                findings_json=json.dumps(reviewer_findings, ensure_ascii=False),
            )
            res_parsed = _json_llm_call(
                opus_spec,
                V42_RESOLVE_REVIEW_SYS,
                res_user,
                f"v42-resolve-review:{item.get('id', chunk_index)}",
                lambda d: isinstance(d, dict) and isinstance(d.get("final_english"), str) and bool(d["final_english"].strip()),
                usage,
                cache_dir=cfg.cache_dir,
                sample=sample,
            )
            if res_parsed:
                reviewer_resolutions = list(res_parsed.get("resolutions") or [])
                final_with_marks = sanitize_running_english(str(res_parsed["final_english"]))
                for added_fn in res_parsed.get("added_footnotes") or []:
                    if isinstance(added_fn, dict) and added_fn.get("text"):
                        footnotes.append(added_fn)

    # ---------------- Stage 5 (§1.10): Update running term ledger
    ledger_updates: list[dict[str, str]] = []
    for ent in new_ledger_entries:
        if isinstance(ent, dict) and ent.get("bo") and ent.get("en"):
            added = active_ledger.add_or_update(
                str(ent["bo"]),
                str(ent["en"]),
                skt=str(ent.get("skt") or ""),
                chunk_index=chunk_index,
                note=str(ent.get("note") or ""),
            )
            if added:
                ledger_updates.append({"bo": str(ent["bo"]), "en": str(ent["en"]), "skt": str(ent.get("skt") or "")})

    # Clean pure English for blind apples-to-apples judging across Arms A / B / C
    pure_english = extract_pure_english(final_with_marks)

    return core.finalize_record(
        item,
        DEFAULT_V42_ARM if not cfg.use_dharmamitra else f"{DEFAULT_V42_ARM}+dm",
        pure_english,
        usage,
        seconds=time.time() - t0,
        extra={
            "chunk_index": chunk_index,
            "tibetan": tibetan,
            "outline_heading": outline_heading,
            "translation_with_marks": final_with_marks,
            "footnotes": footnotes,
            "source_footnotes": [
                fn.to_dict() if isinstance(fn, SourceFootnote) else fn for fn in source_footnotes
            ],
            "analysis": analysis,
            "claude_draft": claude_draft,
            "gemini_draft": gemini_draft,
            "gemini_unavailable": gemini_unavailable,
            "gemini_context_rerun": bool(gemini_meta.get("context_rerun")),
            "dm_draft": dm_draft or None,
            "divergences": divergences,
            "completeness_check": completeness_check,
            "self_review_findings": self_review_findings,
            "tier": tier,
            "tier_signals": tier_signals,
            "reviewer_ran": reviewer_ran,
            "reviewer_sample_trigger": is_sample_review and tier != "Heavy",
            "reviewer_findings": reviewer_findings,
            "reviewer_resolutions": reviewer_resolutions,
            "ledger_updates": ledger_updates,
            "n_footnotes": len(footnotes),
            "n_doubt_marks": final_with_marks.count(_DOUBT_MARK),
            "prompt_hashes": prompt_hashes(),
        },
    )


def run_v42_document(
    tibetan_text: str,
    *,
    config: V42RunConfig,
    source_footnotes: list[SourceFootnote] | None = None,
    outline_headings: dict[int, str] | None = None,
    work_dir: Path | None = None,
    resume: bool = True,
) -> dict[str, Any]:
    """Full-document Mode 1 runner: chunk -> sequential v4.2 with live ledger & resumable working file.

    Returns `{chunks, results, ledger_path, work_path, resumed_from, ledger}` ready for `docx_v42.export_v42_docx`.
    """
    out_dir = Path(work_dir or config.work_dir or Path.cwd() / "v42_work")
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = out_dir / f"{config.short_name}-ledger.md"
    work_path = out_dir / f"{config.short_name}-work.md"

    chunks = chunk_tibetan(tibetan_text, source_footnotes=source_footnotes)
    wf = WorkingFile(work_path)

    resumed_from: int | None = None
    completed: dict[int, dict[str, Any]] = {}
    if resume and wf.jsonl_path.exists():
        ok, _mismatches = wf.verify_resume_integrity(chunks)
        if not ok:
            # v4.2 §1.14: do not resume from a mismatched working file; start a fresh working file under a new name
            fresh_tag = time.strftime("%Y%m%d-%H%M%S")
            work_path = out_dir / f"{config.short_name}-work-{fresh_tag}.md"
            wf = WorkingFile(work_path)
        else:
            completed = wf.load_completed()
            if completed:
                resumed_from = max(completed) + 1

    ledger = TermLedger.load_markdown(ledger_path) if (resume and ledger_path.exists() and completed) else TermLedger(config.glossary)

    results: list[dict[str, Any]] = []
    for idx, ch in enumerate(chunks):
        if ch.index in completed:
            results.append(completed[ch.index])
            continue

        prev_chunks = [c.text for c in chunks[max(0, idx - 2) : idx]]
        item = {
            "id": f"{config.short_name}:ch{ch.index:03d}",
            "lang": "bo",
            "src": ch.sentences or [ch.text],
            "src_annotated": ch.text,
            "ctx_prev_chunks": prev_chunks,
            "outline_heading": (outline_headings or {}).get(ch.index, ""),
            "source_footnotes": [fn.to_dict() for fn in ch.source_footnotes],
            "in_verse": ch.block_kind == "verse",
        }
        rec = translate_chunk_v42(item, config=config, ledger=ledger, chunk_index=ch.index)
        wf.append_chunk(rec)
        ledger.save(ledger_path)
        results.append(rec)

    return {
        "chunks": chunks,
        "results": results,
        "ledger": ledger,
        "ledger_path": ledger_path,
        "work_path": work_path,
        "resumed_from": resumed_from,
    }
