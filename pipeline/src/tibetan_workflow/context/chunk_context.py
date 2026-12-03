"""Tibetan context builders for Arm A (`src10`), Arm B (v4.2 `h`/`c`/`t`), and Arm C (`prev10`+`next5`+metadata).

Preserves exact parity with:
  - Arm A: `src10` preceding context (`<context><preceding_source>...</preceding_source></context>`)
  - Arm B: Tibetan v4.2 Part 3.1 exact verbatim Gemini prompt (`BASE` + `mk(o)` with `h`, `c`, `t`, `GENRE`,
           body Tibetan with inline `༼ ༽` kept and source footnote references removed; zero English/glossary/footnotes)
  - Arm C: Chinese E23 bidirectional context (`<work_metadata>` + `<preceding_source>` prev10 + `<following_source>` next5)
"""

from __future__ import annotations

import re
from typing import Any

V42_GEMINI_MODEL = "gemini:gemini-4-argon@high"

_FOOTNOTE_REF_RE = re.compile(r"\[\^[^\]]+\]|[\u00B9\u00B2\u00B3\u2070-\u2079]+")


def prev_sentences(item: dict[str, Any], k: int = 10) -> list[str]:
    """Return up to the last `k` preceding Tibetan source sentences."""
    if k <= 0:
        return []
    prev = item.get("ctx_prev_src") or item.get("ctx_prev_src40") or []
    if isinstance(prev, str):
        prev = [prev] if prev.strip() else []
    if len(prev) < k and item.get("ctx_prev_src40"):
        prev = item["ctx_prev_src40"]
    return [str(s).strip() for s in list(prev)[-k:] if str(s).strip()]


def next_sentences(item: dict[str, Any], k: int = 5) -> list[str]:
    """Return up to the first `k` following Tibetan source sentences."""
    if k <= 0:
        return []
    nxt = item.get("ctx_next_src") or []
    if isinstance(nxt, str):
        nxt = [nxt] if nxt.strip() else []
    return [str(s).strip() for s in list(nxt)[:k] if str(s).strip()]


def prev_chunks_for_v42(item: dict[str, Any], k: int = 2) -> list[str]:
    """Return up to the last `k` preceding Tibetan chunks for v4.2 Part 3.1 `c`.

    Uses `ctx_prev_chunks` if provided; otherwise falls back cleanly to joining `ctx_prev_src[-10:]`
    into <=2 preceding Tibetan chunks so benchmark items without explicit `ctx_prev_chunks` still
    give Gemini the exact ~2-chunk Tibetan context required by v4.2 §3.1.
    """
    if k <= 0:
        return []
    chunks = item.get("ctx_prev_chunks")
    if isinstance(chunks, list) and chunks:
        cleaned = [strip_footnote_markers_for_gemini(str(c)) for c in chunks[-k:] if str(c).strip()]
        if cleaned:
            return cleaned
    prev = prev_sentences(item, 10)
    if not prev:
        return []
    if len(prev) <= 5:
        return [strip_footnote_markers_for_gemini(" ".join(prev))]
    mid = len(prev) // 2
    return [
        strip_footnote_markers_for_gemini(" ".join(prev[:mid])),
        strip_footnote_markers_for_gemini(" ".join(prev[mid:])),
    ]


def strip_footnote_markers_for_gemini(text: str) -> str:
    """Remove source footnote references while keeping body Tibetan and inline `༼ ༽` intact (v4.2 §3.1)."""
    return re.sub(r"[ \t]{2,}", " ", _FOOTNOTE_REF_RE.sub("", text or "")).strip()


def build_src10_context(item: dict[str, Any], k: int = 10) -> str:
    """Arm A `+ctx` (`src10`) context block, byte-aligned with Chinese `methods.src10_context`."""
    prev = prev_sentences(item, k)
    if not prev:
        return ""
    return "<context>\n<preceding_source>\n" + "\n".join(prev) + "\n</preceding_source>\n</context>"


def infer_tibetan_school(
    *,
    stratum: str = "",
    hard_stratum: str = "",
    byline: str = "",
    title: str = "",
    collection: str = "",
    section: str = "",
) -> str:
    """Deterministically infer Tibetan Buddhist tradition/genre from work metadata."""
    hay = " ".join((title, byline, section, collection, stratum, hard_stratum))
    low = hay.lower()
    if any(k in hay for k in ("དབུ་མ", "ཀླུ་སྒྲུབ", "ཟླ་བ་གྲགས་པ", "ཞི་བ་ལྷ")) or "madhyamaka" in low:
        return "Madhyamaka"
    if any(k in hay for k in ("སེམས་ཙམ", "རྣལ་འབྱོར་སྤྱོད་པ", "ཐོགས་མེད", "དབྱིག་གཉེན")) or "yogacara" in low or "yogācāra" in low or "cittamatra" in low:
        return "Yogācāra / Cittamātra"
    if any(k in hay for k in ("ཚད་མ", "ཕྱོགས་གླང", "ཆོས་གྲགས")) or "pramana" in low or "pramāṇa" in low:
        return "Pramāṇa / Epistemology"
    if any(k in hay for k in ("མངོན་པ", "ཆོས་མངོན་པ")) or "abhidharma" in low:
        return "Abhidharma"
    if any(k in hay for k in ("རྒྱུད་འབུམ", "རྒྱུད་འགྲེལ", "གཟུངས་འདུས", "སྒྲུབ་ཐབས", "དཀྱིལ་འཁོར")) or "tantra" in low or "esoteric" in low or "dharani" in low:
        return "Vajrayāna / Tantra"
    if any(k in hay for k in ("འདུལ་བ",)) or "vinaya" in low:
        return "Vinaya (Mūlasarvāstivāda)"
    if any(k in hay for k in ("ཤེར་ཕྱིན", "འབུམ")) or "prajnaparamita" in low or "prajñāpāramitā" in low:
        return "Prajñāpāramitā"
    if any(k in hay for k in ("མདོ་སྡེ", "དཀོན་བརྩེགས", "ཕལ་ཆེན")) or "sutra" in low or "sūtra" in low:
        return "Mahāyāna Sūtra"
    if "rnying ma" in low or "nyingma" in low or "khyentse" in low:
        return "Nyingma / Tibetan Buddhist"
    if "tsadra" in low:
        return "Tibetan Scholastic Treatise"
    if "lotsawa" in low:
        return "Tibetan Liturgical / Devotional"
    return "Classical Tibetan Buddhist Canon"


def format_tibetan_work_metadata(item: dict[str, Any]) -> str:
    """Compact deterministic `<work_metadata>` card for Arm C (Tibetan analogue of E23 `format_work_metadata`)."""
    wm = item.get("work_metadata") or {}
    work_id = str(item.get("work") or wm.get("toh_id") or wm.get("work") or "").strip()
    title = str(wm.get("title") or item.get("title") or wm.get("title_bo") or "unknown").strip()
    byline = str(wm.get("byline") or item.get("byline") or wm.get("translators") or "unknown").strip()
    era = str(wm.get("era") or item.get("era") or wm.get("collection") or "unknown").strip()
    stratum = str(wm.get("stratum") or item.get("stratum") or item.get("hard_stratum") or "unknown").strip()
    school = str(wm.get("inferred_school") or "").strip() or infer_tibetan_school(
        stratum=stratum,
        hard_stratum=str(item.get("hard_stratum") or ""),
        byline=byline,
        title=title,
        collection=str(wm.get("collection") or ""),
        section=str(wm.get("section_bo") or ""),
    )

    in_verse = bool(wm.get("in_verse") or item.get("in_verse"))
    surr_verse = bool(wm.get("surrounding_in_verse") or item.get("surrounding_in_verse"))
    if wm.get("form"):
        form = str(wm["form"]) + (" (verse nearby)" if surr_verse and "verse" not in str(wm["form"]).lower() else "")
    elif in_verse:
        form = "verse (tshigs bcad)"
    else:
        form = "prose" + (" (verse nearby)" if surr_verse else "")

    punct = str(wm.get("punctuation") or item.get("punctuation") or "").strip()
    if punct in ("sparse_archaic", "unpunctuated_verse", "archaic_old_tibetan"):
        punct_str = f"{punct} (sparse/archaic — verify clause breaks directly from Tibetan grammar)"
    elif punct:
        punct_str = punct
    else:
        punct_str = "standard_shad"

    title_str = f"{title} ({work_id})" if work_id and work_id not in title else title
    return (
        f"Title: {title_str} | Author/Translator: {byline} | Era/Collection: {era}\n"
        f"Genre/Stratum: {stratum} | Tradition: {school} | Form: {form}\n"
        f"Punctuation: {punct_str}"
    )


def build_bidirectional_context(
    item: dict[str, Any],
    *,
    prev_k: int = 10,
    next_k: int = 5,
    extra_blocks: str = "",
) -> str:
    """Arm C `<context>` XML: `<work_metadata>` + `<preceding_source>` (prev10) + `<following_source>` (next5)."""
    prev = prev_sentences(item, prev_k)
    nxt = next_sentences(item, next_k)
    parts = [
        "<context>",
        "<work_metadata>",
        format_tibetan_work_metadata(item),
        "</work_metadata>",
        "<preceding_source>",
        "\n".join(prev) if prev else "(none)",
        "</preceding_source>",
        "<following_source>",
        "\n".join(nxt) if nxt else "(none)",
        "</following_source>",
    ]
    if extra_blocks and extra_blocks.strip():
        parts.append(extra_blocks.strip())
    parts.append("</context>")
    return "\n".join(parts)


# -------------------------------------------------------------------------------- Arm B (v4.2 Part 3.1) Gemini prompt


def build_v42_gemini_prompt(t: str, *, h: str = "", c: str = "", genre: str = "") -> str:
    """EXACT byte-identical v4.2 Part 3.1 `BASE` + `mk(o)` prompt for Gemini 4 Argon (`thinkingLevel: 'high'`).

    Matches lines 219–227 of `tibetan-v4.2-instructions.md` verbatim:
      const BASE=(GENRE ? "The following Tibetan is from "+GENRE+". " : "") +
        "Translate the Tibetan passage given at the end into English. " +
        "Translate every word and sentence; do not skip or summarize. " +
        "Put all Sanskrit words in IAST. " +
        "Output only the English translation of the passage.\\n\\n";
      const mk=o=>BASE +
        (o.h ? "Outline heading above the passage. Context only; do not translate it:\\n"+o.h+"\\n\\n" : "") +
        (o.c ? "Tibetan immediately before the passage. Context only; do not translate it:\\n"+o.c+"\\n\\n" : "") +
        "Passage to translate:\\n"+o.t;
    """
    g = (genre or "").strip()
    base = (
        (f"The following Tibetan is from {g}. " if g else "")
        + "Translate the Tibetan passage given at the end into English. "
        + "Translate every word and sentence; do not skip or summarize. "
        + "Put all Sanskrit words in IAST. "
        + "Output only the English translation of the passage.\n\n"
    )
    out = base
    if h and h.strip():
        out += "Outline heading above the passage. Context only; do not translate it:\n" + h.strip() + "\n\n"
    if c and c.strip():
        out += "Tibetan immediately before the passage. Context only; do not translate it:\n" + c.strip() + "\n\n"
    out += "Passage to translate:\n" + t
    return out


def prepare_v42_gemini_inputs(
    item: dict[str, Any],
    *,
    genre: str = "",
    include_context: bool = True,
) -> dict[str, str]:
    """Build strictly isolated `{t, h, c, genre, prompt}` for v4.2 Part 3.1 Gemini call.

    Sends ONLY body Tibetan (inline `༼ ༽` kept, source footnote references removed), outline heading `h`,
    and up to 2 preceding Tibetan chunks `c`. Strictly NO English, NO glossary, NO source footnotes.
    """
    raw_src = item.get("src_annotated") or item.get("src") or ""
    if isinstance(raw_src, list):
        raw_t = "\n".join(str(s) for s in raw_src)
    else:
        raw_t = str(raw_src)
    t = strip_footnote_markers_for_gemini(raw_t)
    h = strip_footnote_markers_for_gemini(str(item.get("outline_heading") or "")) if include_context else ""
    prev_c = prev_chunks_for_v42(item, k=2) if include_context else []
    c = "\n\n".join(prev_c)
    g = (genre or str((item.get("work_metadata") or {}).get("genre_desc") or "")).strip()
    return {
        "t": t,
        "h": h,
        "c": c,
        "genre": g,
        "prompt": build_v42_gemini_prompt(t, h=h, c=c, genre=g),
    }
