"""Faithful Tibetan-English Translation Instructions v4.2 (§1.2) chunker & Tibetan text utilities.

Implements every rule of v4.2 §1.2:
  1. If input is already divided by blank lines AND every non-empty block ends at a shad (`།`/`༎`,
     ignoring trailing spaces/footnote refs/closing brackets), use those chunks verbatim.
  2. Otherwise, join into continuous Tibetan without adding, dropping, or moving a single syllable,
     then split ONLY at shad boundaries (`།`/`༎`), preferring sentence-final particles (`འོ།`,
     `སོ།`, `ཏོ།`, `ནོ།`, `མོ།`, `རོ།`, `ལོ།`, `དོ།`, `གོ།`, `ངོ།`) and verse/stanza endings (`༎`).
  3. Target ~150 syllables or ~5 sentences per chunk.
  4. Never split a mantra block, a bilingual title block (`རྒྱ་གར་སྐད་དུ། ... བོད་སྐད་དུ། ...`),
     a colophon formula (`རྫོགས་སོ། ...`), or an inline variant (`༼ ... ༽`).
  5. Preserve inline `༼ ༽` variants, `[ 679 ]` page/English brackets, and exact syllable attachment
     of source footnotes across joining and chunking.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

# Tibetan Unicode core letter/vowel/subjoined block (excluding tsheg U+0F0B & punctuation).
_TIB_SYL_RE = re.compile(r"[\u0F40-\u0FBC]+")
_TIB_CHAR_RE = re.compile(r"[\u0F00-\u0FFF]")
_SHAD_END_RE = re.compile(r"[།༎༏༐༑༔]\s*(?:\[\^[^\]]+\]|\[[^\]]+\]|༼[^༽]+༽|\s)*$")
_INLINE_VARIANT_RE = re.compile(r"([\u0F40-\u0FBC་]+)\s*༼\s*([^༽]+?)\s*༽")
_FOOTNOTE_REF_RE = re.compile(r"\[\^([^\]]+)\]")
_SENTENCE_FINAL_RE = re.compile(
    r"(?:འོ|སོ|ཏོ|ནོ|མོ|རོ|ལོ|དོ|གོ|ངོ|ཅེས་སོ|ཞེས་སོ|གསུངས་སོ|བྱའོ|རྫོགས་སོ|མཛད་དོ|འགྱུར་རོ|ཡིན་ནོ|མེད་དོ|བཞུགས་སོ)[།༎]+\s*$"
)
_MANTRA_START_RE = re.compile(
    r"(?:ཨོཾ|ཏདྱ་?ཐཱ|ན་མོ་བྷ་ག་ཝ་ཏེ|ན་མཿ|ཧཱུྃ|སྭཱ་ཧཱ|ཕཊ|ཨཱཿ)"
)
_MANTRA_END_RE = re.compile(r"(?:སྭཱ་ཧཱ|ཧཱུྃ་ཕཊ|ཕཊ|ཧཱུྃ)[།༎\s]*$")
_TITLE_BLOCK_START_RE = re.compile(r"རྒྱ་གར་སྐད་དུ[།༎]")
_TITLE_BLOCK_BO_RE = re.compile(r"བོད་སྐད་དུ[།༎]")
_COLOPHON_START_RE = re.compile(r"(?:རྫོགས་སོ[།༎]+|བསྒྱུར་ཅིང་ཞུས་ཏེ་གཏན་ལ་ཕབ་པ|རྒྱ་གར་གྱི་མཁན་པོ)")
_WS_RE = re.compile(r"\s+")


@dataclass
class SourceFootnote:
    """A footnote from the Tibetan source, anchored to a character offset in the source text."""

    id: str
    text: str
    char_offset: int = -1
    syllable_idx: int = -1
    kind: str = "variant"  # "variant" | "note"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "text": self.text,
            "char_offset": self.char_offset,
            "syllable_idx": self.syllable_idx,
            "kind": self.kind,
        }


@dataclass
class ChunkUnit:
    """One Tibetan chunk produced by `chunk_tibetan`, preserving variants and footnotes."""

    index: int
    text: str
    syllables: int
    sentences: list[str] = field(default_factory=list)
    inline_variants: list[dict[str, str]] = field(default_factory=list)
    source_footnotes: list[SourceFootnote] = field(default_factory=list)
    block_kind: str = "body"  # "title_block" | "mantra" | "colophon" | "body"

    def to_dict(self) -> dict[str, Any]:
        return {
            "index": self.index,
            "text": self.text,
            "syllables": self.syllables,
            "sentences": self.sentences,
            "inline_variants": self.inline_variants,
            "source_footnotes": [fn.to_dict() for fn in self.source_footnotes],
            "block_kind": self.block_kind,
        }


def tibetan_syllables(text: str) -> list[str]:
    """Return all Tibetan letter-cluster syllables in `text`."""
    return _TIB_SYL_RE.findall(unicodedata.normalize("NFC", text or ""))


def count_tibetan_syllables(text: str) -> int:
    """Count Tibetan syllables (tsheg-separated letter clusters) in `text`."""
    return len(tibetan_syllables(text))


def normalize_tibetan_for_integrity(text: str) -> str:
    """Strip all whitespace & normalize NFC for v4.2 §1.12 'Tibetan intact' check."""
    return _WS_RE.sub("", unicodedata.normalize("NFC", text or ""))


def extract_inline_variants(text: str) -> list[dict[str, str]]:
    """Extract inline variant pairs `body ༼ inline ༽` per v4.2 §1.4.

    Since Classical Tibetan separates syllables with tsheg (`་`) rather than word spaces,
    matches the trailing `k` syllables before `༼ ... ༽` where `k = count_tibetan_syllables(inline)`
    (minimum 1).
    """
    out: list[dict[str, str]] = []
    for m in _INLINE_VARIANT_RE.finditer(text or ""):
        prefix = m.group(1).strip().rstrip("་")
        inner = m.group(2).strip()
        k = max(1, count_tibetan_syllables(inner))
        prefix_syls = tibetan_syllables(prefix)
        body = "་".join(prefix_syls[-k:]) if prefix_syls else prefix
        out.append({"body": body, "inline": inner})
    return out


def is_already_shad_chunked(text: str) -> bool:
    """True when `text` has >=2 blank-line-separated blocks and EVERY block ends at a shad (`།`/`༎`)."""
    s = unicodedata.normalize("NFC", (text or "").strip())
    if not s:
        return False
    blocks = [b.strip() for b in re.split(r"\n\s*\n+", s) if b.strip()]
    if len(blocks) < 2:
        return False
    return all(bool(_SHAD_END_RE.search(b)) for b in blocks)


def split_tibetan_sentences(text: str) -> list[str]:
    """Split Tibetan text into shad-terminated segments without breaking inside `༼ ༽` or `[ ]`.

    Preserves every single non-whitespace character of `text` in exact order.
    """
    s = unicodedata.normalize("NFC", text or "")
    if not s.strip():
        return []

    segments: list[str] = []
    buf: list[str] = []
    in_variant = 0
    in_bracket = 0
    n = len(s)
    i = 0

    while i < n:
        ch = s[i]
        buf.append(ch)
        if ch == "༼":
            in_variant += 1
        elif ch == "༽" and in_variant > 0:
            in_variant -= 1
        elif ch == "[":
            in_bracket += 1
        elif ch == "]" and in_bracket > 0:
            in_bracket -= 1
        elif ch in "།༎༔" and in_variant == 0 and in_bracket == 0:
            # Consume consecutive shads (e.g. `།།` or `། །`) and immediately attached footnote refs `[^fn]`
            j = i + 1
            while j < n and s[j] in "།༎༔":
                buf.append(s[j])
                j += 1
            # Attach immediately following `[^fn]` marker to the preceding syllable/shad
            while j < n:
                m_fn = _FOOTNOTE_REF_RE.match(s, j)
                if m_fn:
                    buf.append(m_fn.group(0))
                    j = m_fn.end()
                else:
                    break
            # Check if a space + another shad follows immediately (like `། །` ornamental double shad)
            k = j
            while k < n and s[k] in " \t":
                k += 1
            if k < n and s[k] in "།༎":
                while j <= k:
                    buf.append(s[j])
                    j += 1
                while j < n and s[j] in "།༎":
                    buf.append(s[j])
                    j += 1
                # Also attach footnote ref after double shad
                while j < n:
                    m_fn = _FOOTNOTE_REF_RE.match(s, j)
                    if m_fn:
                        buf.append(m_fn.group(0))
                        j = m_fn.end()
                    else:
                        break
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf = []
            i = j
            continue
        i += 1

    rem = "".join(buf).strip()
    if rem:
        if segments and count_tibetan_syllables(rem) == 0:
            # Pure trailing marker/footnote attaches to previous segment
            segments[-1] = f"{segments[-1]} {rem}".strip()
        else:
            segments.append(rem)

    # Merge tiny ornamental opening markers like `༄༅། །` into the following segment
    merged: list[str] = []
    idx = 0
    while idx < len(segments):
        seg = segments[idx]
        if count_tibetan_syllables(seg) == 0 and idx + 1 < len(segments):
            segments[idx + 1] = f"{seg} {segments[idx + 1]}".strip()
        else:
            merged.append(seg)
        idx += 1

    return merged


def _merge_atomic_blocks(segments: list[str]) -> list[tuple[str, str]]:
    """Group segments that v4.2 §1.2 forbids splitting: title blocks, mantras, and colophons.

    Returns list of `(segment_text, block_kind)` tuples.
    """
    out: list[tuple[str, str]] = []
    i = 0
    n = len(segments)
    while i < n:
        seg = segments[i]

        # 1. Title block: `རྒྱ་གར་སྐད་དུ། ... བོད་སྐད་དུ། <title>།`
        if _TITLE_BLOCK_START_RE.search(seg):
            grp = [seg]
            saw_bo = bool(_TITLE_BLOCK_BO_RE.search(seg))
            j = i + 1
            # Keep pulling until we have passed `བོད་སྐད་དུ།` and its Tibetan title segment
            while j < n and len(grp) < 8:
                if saw_bo and count_tibetan_syllables(" ".join(grp)) >= 8 and not _TITLE_BLOCK_BO_RE.search(segments[j]):
                    # If the previous segment was JUST `བོད་སྐད་དུ།`, include the title following it
                    if _TITLE_BLOCK_BO_RE.search(grp[-1]) and count_tibetan_syllables(grp[-1]) <= 5:
                        grp.append(segments[j])
                        j += 1
                    break
                grp.append(segments[j])
                if _TITLE_BLOCK_BO_RE.search(segments[j]):
                    saw_bo = True
                    # Pull the Tibetan title right after `བོད་སྐད་དུ།` if it's a separate segment
                    if j + 1 < n and count_tibetan_syllables(segments[j]) <= 5:
                        j += 1
                        grp.append(segments[j])
                        j += 1
                        break
                j += 1
            out.append((" ".join(grp), "title_block"))
            i = j
            continue

        # 2. Colophon formula: `རྫོགས་སོ།། ...` to end of text (if near end, <= 12 segments remaining)
        if _COLOPHON_START_RE.search(seg) and (n - i) <= 10:
            grp = segments[i:]
            out.append((" ".join(grp), "colophon"))
            break

        # 3. Mantra block: starts with `ཨོཾ` / `ཏདྱཐཱ` / `ན་མོ` etc. and continues until `སྭཱ་ཧཱ` / `ཕཊ` / `ཧཱུྃ`
        if _MANTRA_START_RE.search(seg) and not _MANTRA_END_RE.search(seg):
            grp = [seg]
            j = i + 1
            found_end = False
            while j < n and len(grp) < 12:
                grp.append(segments[j])
                if _MANTRA_END_RE.search(segments[j]):
                    found_end = True
                    j += 1
                    break
                # Stop if we hit a clear Tibetan prose verb ending without mantra markers
                if _SENTENCE_FINAL_RE.search(segments[j]) and not _MANTRA_START_RE.search(segments[j]):
                    break
                j += 1
            if found_end:
                out.append((" ".join(grp), "mantra"))
                i = j
                continue

        if _MANTRA_START_RE.search(seg) and _MANTRA_END_RE.search(seg):
            out.append((seg, "mantra"))
            i += 1
            continue

        out.append((seg, "body"))
        i += 1
    return out


def _map_footnotes_to_chunks(
    raw_text: str,
    chunks: list[ChunkUnit],
    footnotes: list[SourceFootnote] | None,
) -> None:
    """Attach `SourceFootnote` records to their exact chunk and relative syllable index."""
    if not footnotes:
        return
    # Map each footnote either by inline `[^id]` token or by normalized non-whitespace character offset.
    norm_raw = normalize_tibetan_for_integrity(raw_text)
    chunk_spans: list[tuple[int, int, ChunkUnit]] = []
    cursor = 0
    for ch in chunks:
        c_norm = normalize_tibetan_for_integrity(ch.text)
        pos = norm_raw.find(c_norm, cursor)
        if pos == -1:
            pos = cursor
        chunk_spans.append((pos, pos + len(c_norm), ch))
        cursor = pos + len(c_norm)

    for fn in footnotes:
        token = f"[^{fn.id}]"
        matched = False
        for ch in chunks:
            if token in ch.text:
                idx = ch.text.index(token)
                rel_syl = count_tibetan_syllables(ch.text[:idx])
                ch.source_footnotes.append(
                    SourceFootnote(
                        id=fn.id,
                        text=fn.text,
                        char_offset=idx,
                        syllable_idx=rel_syl,
                        kind=fn.kind,
                    )
                )
                matched = True
                break
        if matched:
            continue

        # Fallback: locate by original char_offset mapped into whitespace-stripped coordinates
        if fn.char_offset >= 0:
            norm_off = len(normalize_tibetan_for_integrity(raw_text[: fn.char_offset]))
            for start, end, ch in chunk_spans:
                if start <= norm_off <= end:
                    rel_char = norm_off - start
                    # Convert normalized offset inside chunk back to syllable count
                    acc = 0
                    raw_idx = 0
                    for idx_c, c_ch in enumerate(ch.text):
                        if not c_ch.isspace():
                            acc += 1
                        if acc >= rel_char:
                            raw_idx = idx_c + 1
                            break
                    ch.source_footnotes.append(
                        SourceFootnote(
                            id=fn.id,
                            text=fn.text,
                            char_offset=raw_idx,
                            syllable_idx=count_tibetan_syllables(ch.text[:raw_idx]),
                            kind=fn.kind,
                        )
                    )
                    matched = True
                    break
        if not matched and chunks:
            chunks[-1].source_footnotes.append(fn)


def chunk_tibetan(
    text: str,
    *,
    target_syllables: int = 150,
    min_syllables: int = 90,
    max_syllables: int = 210,
    target_sentences: int = 5,
    source_footnotes: list[SourceFootnote] | None = None,
    respect_existing_breaks: bool = True,
) -> list[ChunkUnit]:
    """Chunk Tibetan source text faithfully per v4.2 §1.2.

    Guarantees:
      - Joining and chunking NEVER alter Tibetan content:
        `normalize_tibetan_for_integrity("".join(c.text for c in chunks)) == normalize_tibetan_for_integrity(text)`.
      - Every break falls at a shad (`།`/`༎`), unless input itself contains no shad.
      - Mantras, title blocks (`རྒྱ་གར་སྐད་དུ།...བོད་སྐད་དུ།...`), and colophons are never split.
      - Source footnotes stay attached to their exact chunks & syllables.
    """
    nfc = unicodedata.normalize("NFC", (text or "").strip())
    if not nfc:
        return []

    if respect_existing_breaks and is_already_shad_chunked(nfc):
        raw_blocks = [b.strip() for b in re.split(r"\n\s*\n+", nfc) if b.strip()]
        chunks = [
            ChunkUnit(
                index=idx,
                text=blk,
                syllables=count_tibetan_syllables(blk),
                sentences=split_tibetan_sentences(blk),
                inline_variants=extract_inline_variants(blk),
                block_kind=(
                    "title_block"
                    if _TITLE_BLOCK_START_RE.search(blk)
                    else ("colophon" if _COLOPHON_START_RE.search(blk) else "body")
                ),
            )
            for idx, blk in enumerate(raw_blocks, 1)
        ]
        _map_footnotes_to_chunks(nfc, chunks, source_footnotes)
        return chunks

    # Join continuous text (replacing single/folio linebreaks with single space, preserving all characters)
    joined = re.sub(r"\s*\n+\s*", " ", nfc).strip()
    segments = split_tibetan_sentences(joined)
    atomic_blocks = _merge_atomic_blocks(segments)

    chunks: list[ChunkUnit] = []
    cur_segs: list[str] = []
    cur_syl = 0
    cur_kind = "body"

    def _flush() -> None:
        nonlocal cur_segs, cur_syl, cur_kind
        if not cur_segs:
            return
        chunk_txt = " ".join(cur_segs).strip()
        chunks.append(
            ChunkUnit(
                index=len(chunks) + 1,
                text=chunk_txt,
                syllables=count_tibetan_syllables(chunk_txt),
                sentences=split_tibetan_sentences(chunk_txt),
                inline_variants=extract_inline_variants(chunk_txt),
                block_kind=cur_kind,
            )
        )
        cur_segs = []
        cur_syl = 0
        cur_kind = "body"

    for seg_text, kind in atomic_blocks:
        seg_syl = count_tibetan_syllables(seg_text)

        # Title blocks and colophons stay cleanly bounded without ever splitting mid-block.
        if kind == "title_block":
            _flush()
            cur_segs = [seg_text]
            cur_syl = seg_syl
            cur_kind = "title_block"
            _flush()
            continue

        if kind == "colophon":
            if cur_segs and cur_syl + seg_syl > max_syllables:
                _flush()
            cur_segs.append(seg_text)
            cur_syl += seg_syl
            cur_kind = "colophon" if len(cur_segs) == 1 else cur_kind
            _flush()
            continue

        # If adding this atomic block (including mantra) would exceed max_syllables and we already have content, flush first.
        if cur_segs and cur_syl + seg_syl > max_syllables:
            _flush()

        cur_segs.append(seg_text)
        cur_syl += seg_syl
        if kind == "mantra" and len(cur_segs) == 1:
            cur_kind = "mantra"

        # Prefer breaking cleanly once near target_syllables or target_sentences at a sentence-final verb or double shad
        is_strong_break = bool(_SENTENCE_FINAL_RE.search(seg_text)) or seg_text.rstrip().endswith("༎")
        if cur_syl >= target_syllables or (len(cur_segs) >= target_sentences and cur_syl >= min_syllables):
            if is_strong_break or cur_syl >= int(target_syllables * 1.15):
                _flush()

    _flush()

    # Verify strict v4.2 §1.12 Tibetan-intact invariant
    orig_norm = normalize_tibetan_for_integrity(nfc)
    out_norm = normalize_tibetan_for_integrity("".join(c.text for c in chunks))
    if orig_norm != out_norm:
        raise AssertionError(
            f"Tibetan chunker violated syllable integrity invariant: input len={len(orig_norm)}, output len={len(out_norm)}"
        )

    _map_footnotes_to_chunks(nfc, chunks, source_footnotes)
    return chunks
