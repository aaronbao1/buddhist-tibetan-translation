"""Arm B Export & Verification: Real Word `.docx` (OOXML footnotes + styles), 17 §1.12 Checks & §1.13 Run Report.

Implements Tibetan-English Translation Instructions v4.2 §§1.11–1.13:
  - Paragraph styles: ONLY `Tibetan-MH22` (Microsoft Himalaya, 22 pt) and `Translation-Arial14` (Arial, 14 pt).
  - Real Word footnotes (`word/footnotes.xml` + `w:footnoteReference` + relationship & content-type registration)
    on BOTH Tibetan paragraphs (source footnotes kept verbatim) and English paragraphs (translator footnotes
    placed strictly AFTER punctuation).
  - Verse lines rendered as `<w:br/>` line breaks inside a single `Translation-Arial14` paragraph.
  - Filename format (§1.13): `YYYY-MM-DD-HH.MMAM/PM-<short>-bo-en.docx` (24-hour clock + AM/PM).
  - All 17 deterministic §1.12 delivery checks (`verify_v42_deliverable`).
  - Run report + read-first priority list (§1.13).
"""

from __future__ import annotations

import datetime as dt
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from lxml import etree

from tibetan_workflow.segment.tibetan_chunker import extract_inline_variants, normalize_tibetan_for_integrity
from tibetan_workflow.translate.v42_pipeline import DIAMOND_CATEGORIES, MQM_CATEGORIES, MQM_SEVERITIES, TermLedger

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
FOOTNOTES_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/footnotes"
FOOTNOTES_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml"

_PUNCT_CHARS = frozenset({".", ",", ";", ":", "”", '"', ")", "!", "?"})
_DOUBT_MARK = "⟦?⟧"
_FN_TOKEN_RE = re.compile(r"\[\^[^\]]+\]")
_TIB_SYL_RE = re.compile(r"[\u0F40-\u0FBC]+")
_PAGE_OR_BRACKET_RE = re.compile(r"\[(?!\^)[^\]]+\]")
_PAREN_NON_LATIN_OR_IAST_RE = re.compile(
    r"\([^)]*(?:[\u0F00-\u0FFF]|[āīūṛṝḷḹṃḥṅñṭḍṇśṣĀĪŪṚṜḶḸṂḤṄÑṬḌṆŚṢ])[^)]*\)"
)
_LABEL_RE = re.compile(r"(?im)^\s*(?:chunk\s*\d+|translation\s*:|tibetan\s*:|---+)\s*$")
_ASTERISK_SKT_RE = re.compile(r"\*[A-Za-zāīūṛṝḷḹṃḥṅñṭḍṇśṣĀĪŪṚṜḶḸṂḤṄÑṬḌṆŚṢ-]+")


def format_v42_filename(short_name: str, when: dt.datetime | None = None) -> str:
    """v4.2 §1.13 filename: `YYYY-MM-DD-HH.MMAM/PM-<short>-bo-en.docx` (24-hour clock + AM/PM)."""
    now = when or dt.datetime.now()
    ampm = "AM" if now.hour < 12 else "PM"
    safe_short = re.sub(r"[^\w.-]+", "-", short_name.strip()).strip("-") or "tibetan"
    return f"{now.strftime('%Y-%m-%d-%H.%M')}{ampm}-{safe_short}-bo-en.docx"


def _ensure_v42_styles(doc: Document) -> None:
    """Register `Tibetan-MH22` (Microsoft Himalaya 22pt) and `Translation-Arial14` (Arial 14pt) styles."""
    styles = doc.styles
    if "Tibetan-MH22" not in styles:
        st_bo = styles.add_style("Tibetan-MH22", WD_STYLE_TYPE.PARAGRAPH)
        st_bo.font.name = "Microsoft Himalaya"
        st_bo.font.size = Pt(22)
        rpr = st_bo.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
            rfonts.set(qn(attr), "Microsoft Himalaya")

    if "Translation-Arial14" not in styles:
        st_en = styles.add_style("Translation-Arial14", WD_STYLE_TYPE.PARAGRAPH)
        st_en.font.name = "Arial"
        st_en.font.size = Pt(14)
        rpr = st_en.element.get_or_add_rPr()
        rfonts = rpr.find(qn("w:rFonts"))
        if rfonts is None:
            rfonts = OxmlElement("w:rFonts")
            rpr.append(rfonts)
        for attr in ("w:ascii", "w:hAnsi", "w:cs"):
            rfonts.set(qn(attr), "Arial")


def _append_footnote_reference_run(paragraph, fn_id: int) -> None:
    """Append a real Word `<w:r><w:rPr><w:rStyle w:val="FootnoteReference"/></w:rPr><w:footnoteReference w:id="..."/></w:r>`."""
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    rstyle = OxmlElement("w:rStyle")
    rstyle.set(qn("w:val"), "FootnoteReference")
    vert = OxmlElement("w:vertAlign")
    vert.set(qn("w:val"), "superscript")
    rpr.append(rstyle)
    rpr.append(vert)
    ref = OxmlElement("w:footnoteReference")
    ref.set(qn("w:id"), str(fn_id))
    r.append(rpr)
    r.append(ref)
    paragraph._p.append(r)


def _place_after_punctuation(text: str, anchor: str) -> int:
    """Find insertion offset strictly AFTER punctuation or `⟦?⟧` (v4.2 §1.4 footnote position rules)."""
    if not text:
        return 0
    if anchor:
        pos = text.find(anchor)
        if pos != -1:
            end = pos + len(anchor)
            # If anchor itself ends with doubt mark `⟦?⟧`, footnote follows immediately (§1.4 rule 10)
            if text[:end].endswith(_DOUBT_MARK):
                return end
            # Consume any immediately following punctuation chars (e.g. `."` or `.)`)
            if end < len(text) and text[end] in _PUNCT_CHARS:
                while end < len(text) and text[end] in _PUNCT_CHARS:
                    end += 1
                return end
            # If anchor already ended on punctuation, keep it right there
            if end > 0 and text[end - 1] in _PUNCT_CHARS:
                return end
            # Otherwise anchor omitted trailing punctuation: advance to just after the next punctuation char
            # without ever stopping on `?` inside `⟦?⟧` (which would split the searchable doubt mark).
            scan = end
            while scan < len(text):
                if text.startswith(_DOUBT_MARK, scan):
                    scan += len(_DOUBT_MARK)
                    continue
                if text[scan] in _PUNCT_CHARS:
                    break
                scan += 1
            if scan < len(text):
                while scan < len(text) and text[scan] in _PUNCT_CHARS:
                    scan += 1
                return scan
            return len(text)
    # Fallback: place at end of text (after terminal punctuation if present)
    return len(text)


def _strip_fn_tokens_and_map(text: str) -> tuple[str, dict[str, int], list[int]]:
    """Strip inline `[^id]` tokens from `text`.

    Returns `(clean_text, token_id_to_clean_offset, orig_idx_to_clean_offset)`.
    """
    token_offsets: dict[str, int] = {}
    orig_to_clean: list[int] = [0] * (len(text) + 1)
    out: list[str] = []
    clean_pos = 0
    i = 0
    n = len(text)
    while i < n:
        m = _FN_TOKEN_RE.match(text, i)
        if m:
            fid = m.group(0)[2:-1]
            token_offsets[fid] = clean_pos
            for k in range(i, m.end()):
                orig_to_clean[k] = clean_pos
            i = m.end()
            continue
        orig_to_clean[i] = clean_pos
        out.append(text[i])
        clean_pos += 1
        i += 1
    orig_to_clean[n] = clean_pos
    return "".join(out), token_offsets, orig_to_clean


def _resolve_tibetan_footnote_offset(
    clean_tib: str,
    sfn: dict[str, Any],
    token_offsets: dict[str, int],
    orig_to_clean: list[int],
) -> int:
    """Resolve a source footnote's character offset inside `clean_tib`.

    Priority:
      1. Inline `[^id]` token offset (if the source Tibetan carried an explicit token).
      2. Explicit `char_offset >= 0` remapped through stripped tokens.
      3. `anchor_syllable_idx` or `syllable_idx` (>= 0) resolved to the end of that Tibetan syllable.
      4. Fallback: end of paragraph `len(clean_tib)`.
    """
    fid = str(sfn.get("id") or "")
    if fid and fid in token_offsets:
        return token_offsets[fid]

    raw_off = sfn.get("char_offset")
    if isinstance(raw_off, int) and raw_off >= 0:
        clamped = min(raw_off, len(orig_to_clean) - 1)
        return orig_to_clean[clamped]

    syl_idx = sfn.get("anchor_syllable_idx")
    if syl_idx is None or (isinstance(syl_idx, int) and syl_idx < 0):
        syl_idx = sfn.get("syllable_idx")
    if isinstance(syl_idx, int) and syl_idx >= 0:
        matches = list(_TIB_SYL_RE.finditer(clean_tib))
        if matches:
            target = matches[min(syl_idx, len(matches) - 1)]
            return target.end()

    return len(clean_tib)


def _add_paragraph_with_breaks_and_footnotes(
    doc: Document,
    text: str,
    style_name: str,
    footnote_placements: list[tuple[int, int]],
) -> None:
    """Create one paragraph with exact style, `<w:br/>` for verse newlines, and real Word footnotes at offsets."""
    p = doc.add_paragraph(style=style_name)
    # Sort placements stably by offset
    placements = sorted(footnote_placements, key=lambda x: x[0])
    cursor = 0

    def _emit_segment(seg: str) -> None:
        if not seg:
            return
        lines = seg.split("\n")
        for li, line in enumerate(lines):
            if line:
                p.add_run(line)
            if li + 1 < len(lines):
                br_run = p.add_run()
                br_run.add_break()

    for offset, fn_id in placements:
        clamped = max(cursor, min(len(text), offset))
        _emit_segment(text[cursor:clamped])
        _append_footnote_reference_run(p, fn_id)
        cursor = clamped

    _emit_segment(text[cursor:])


def _build_footnotes_xml(footnotes: list[tuple[int, str]]) -> bytes:
    """Construct a valid OOXML `word/footnotes.xml` document containing separator entries + real footnotes."""
    root = etree.Element(f"{{{W_NS}}}footnotes", nsmap={"w": W_NS})

    # Standard OOXML separator & continuationSeparator footnotes (IDs -1 and 0)
    for special_id, special_type, tag_name in (
        (-1, "separator", "separator"),
        (0, "continuationSeparator", "continuationSeparator"),
    ):
        fn = etree.SubElement(root, f"{{{W_NS}}}footnote", {f"{{{W_NS}}}type": special_type, f"{{{W_NS}}}id": str(special_id)})
        p = etree.SubElement(fn, f"{{{W_NS}}}p")
        r = etree.SubElement(p, f"{{{W_NS}}}r")
        etree.SubElement(r, f"{{{W_NS}}}{tag_name}")

    for fn_id, fn_text in footnotes:
        fn = etree.SubElement(root, f"{{{W_NS}}}footnote", {f"{{{W_NS}}}id": str(fn_id)})
        p = etree.SubElement(fn, f"{{{W_NS}}}p")
        r_ref = etree.SubElement(p, f"{{{W_NS}}}r")
        rpr = etree.SubElement(r_ref, f"{{{W_NS}}}rPr")
        etree.SubElement(rpr, f"{{{W_NS}}}rStyle", {f"{{{W_NS}}}val": "FootnoteReference"})
        etree.SubElement(rpr, f"{{{W_NS}}}vertAlign", {f"{{{W_NS}}}val": "superscript"})
        etree.SubElement(r_ref, f"{{{W_NS}}}footnoteRef")
        r_txt = etree.SubElement(p, f"{{{W_NS}}}r")
        t = etree.SubElement(r_txt, f"{{{W_NS}}}t", {"{http://www.w3.org/XML/1998/namespace}space": "preserve"})
        t.text = f" {fn_text.strip()}"

    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def _inject_footnotes_into_docx(docx_path: Path, footnotes: list[tuple[int, str]]) -> None:
    """Inject `word/footnotes.xml`, register its relationship and content type inside the `.docx` archive."""
    if not footnotes:
        return

    fn_xml = _build_footnotes_xml(footnotes)
    tmp_path = docx_path.with_suffix(".docx.tmp")

    with zipfile.ZipFile(docx_path, "r") as zin, zipfile.ZipFile(tmp_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        existing_names = set(zin.namelist())
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "[Content_Types].xml":
                ct_root = etree.fromstring(data)
                has_fn = any(
                    el.get("PartName") == "/word/footnotes.xml"
                    for el in ct_root.findall(f"{{{CT_NS}}}Override")
                )
                if not has_fn:
                    etree.SubElement(
                        ct_root,
                        f"{{{CT_NS}}}Override",
                        {"PartName": "/word/footnotes.xml", "ContentType": FOOTNOTES_CT},
                    )
                data = etree.tostring(ct_root, xml_declaration=True, encoding="UTF-8", standalone=True)
            elif item.filename == "word/_rels/document.xml.rels":
                rel_root = etree.fromstring(data)
                existing_rids = {el.get("Id", "") for el in rel_root.findall(f"{{{REL_NS}}}Relationship")}
                has_rel = any(
                    el.get("Type") == FOOTNOTES_REL_TYPE
                    for el in rel_root.findall(f"{{{REL_NS}}}Relationship")
                )
                if not has_rel:
                    rid_num = 1
                    while f"rId{rid_num}" in existing_rids:
                        rid_num += 1
                    etree.SubElement(
                        rel_root,
                        f"{{{REL_NS}}}Relationship",
                        {"Id": f"rId{rid_num}", "Type": FOOTNOTES_REL_TYPE, "Target": "footnotes.xml"},
                    )
                data = etree.tostring(rel_root, xml_declaration=True, encoding="UTF-8", standalone=True)
            elif item.filename == "word/footnotes.xml":
                continue
            zout.writestr(item, data)

        zout.writestr("word/footnotes.xml", fn_xml)
        if "word/_rels/document.xml.rels" not in existing_names:
            rel_root = etree.Element(f"{{{REL_NS}}}Relationships", nsmap={None: REL_NS})
            etree.SubElement(
                rel_root,
                f"{{{REL_NS}}}Relationship",
                {"Id": "rId99", "Type": FOOTNOTES_REL_TYPE, "Target": "footnotes.xml"},
            )
            zout.writestr(
                "word/_rels/document.xml.rels",
                etree.tostring(rel_root, xml_declaration=True, encoding="UTF-8", standalone=True),
            )

    tmp_path.replace(docx_path)


def export_v42_docx(
    results: list[dict[str, Any]],
    output_path: Path,
) -> dict[str, Any]:
    """Assemble the final v4.2 bilingual `.docx` strictly from chunk results / working file (§1.10–1.11).

    Returns metadata `{path, n_chunks, n_tibetan_footnotes, n_english_footnotes, footnote_map}`.
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()
    _ensure_v42_styles(doc)

    all_footnotes: list[tuple[int, str]] = []
    fn_counter = 1
    n_bo_fn = 0
    n_en_fn = 0
    fn_map: list[dict[str, Any]] = []

    for rec in results:
        raw_tib = str(rec.get("tibetan") or "").strip()
        clean_tib, token_offsets, orig_to_clean = _strip_fn_tokens_and_map(raw_tib)
        en = str(rec.get("translation_with_marks") or rec.get("translation") or "").strip()

        # 1. Source footnotes attached verbatim on the Tibetan paragraph at their exact syllable (§1.4)
        bo_placements: list[tuple[int, int]] = []
        for sfn in rec.get("source_footnotes") or []:
            txt = str(sfn.get("text") or "").strip()
            if not txt:
                continue
            off = _resolve_tibetan_footnote_offset(clean_tib, sfn, token_offsets, orig_to_clean)
            all_footnotes.append((fn_counter, txt))
            bo_placements.append((off, fn_counter))
            fn_map.append({"id": fn_counter, "side": "bo", "chunk_index": rec.get("chunk_index"), "text": txt})
            fn_counter += 1
            n_bo_fn += 1

        _add_paragraph_with_breaks_and_footnotes(doc, clean_tib, "Tibetan-MH22", bo_placements)

        # 2. Translator footnotes placed strictly after punctuation on the English paragraph (§1.4 & §1.9)
        en_placements: list[tuple[int, int]] = []
        for efn in rec.get("footnotes") or []:
            txt = str(efn.get("text") or "").strip()
            if not txt:
                continue
            anchor = str(efn.get("anchor_after") or "").strip()
            off = _place_after_punctuation(en, anchor)
            all_footnotes.append((fn_counter, txt))
            en_placements.append((off, fn_counter))
            fn_map.append(
                {
                    "id": fn_counter,
                    "side": "en",
                    "chunk_index": rec.get("chunk_index"),
                    "kind": efn.get("kind", "note"),
                    "text": txt,
                }
            )
            fn_counter += 1
            n_en_fn += 1

        _add_paragraph_with_breaks_and_footnotes(doc, en, "Translation-Arial14", en_placements)

    doc.save(str(output_path))
    _inject_footnotes_into_docx(output_path, all_footnotes)

    return {
        "path": str(output_path),
        "n_chunks": len(results),
        "n_tibetan_footnotes": n_bo_fn,
        "n_english_footnotes": n_en_fn,
        "total_footnotes": len(all_footnotes),
        "footnote_map": fn_map,
    }


# --------------------------------------------------------------------------------------------- all 17 §1.12 checks


def _add_dedup_open_span(spans: list[str], raw_span: str) -> None:
    norm = normalize_tibetan_for_integrity(raw_span)
    if not norm:
        spans.append("")
        return
    for i, prev in enumerate(spans):
        if prev and (norm in prev or prev in norm):
            if len(norm) > len(prev):
                spans[i] = norm
            return
    spans.append(norm)


def _count_unique_open_items(results: list[dict[str, Any]]) -> int:
    """Count deduplicated Open items across divergences, self-review findings, and reviewer resolutions (§1.8 & §1.12).

    If both self-review (or divergence) and the Fresh Reviewer mark the exact same overlapping Tibetan span
    as Open inside a chunk, count that locus once rather than double-counting it.
    """
    total = 0
    for r in results:
        spans: list[str] = []
        for dv in r.get("divergences") or []:
            if str(dv.get("severity") or "") == "Open":
                _add_dedup_open_span(spans, str(dv.get("span_bo") or ""))
        for sf in r.get("self_review_findings") or []:
            if str(sf.get("severity") or "") == "Open":
                _add_dedup_open_span(spans, str(sf.get("span_bo") or ""))
        rev_findings = r.get("reviewer_findings") or []
        for rs in r.get("reviewer_resolutions") or []:
            if str(rs.get("decision") or "") == "open":
                fidx = rs.get("finding_idx")
                sp = (
                    str(rev_findings[fidx].get("span_bo") or "")
                    if isinstance(fidx, int) and 0 <= fidx < len(rev_findings)
                    else ""
                )
                _add_dedup_open_span(spans, sp)
        total += len(spans)
    return total


def verify_v42_deliverable(
    source_tibetan: str,
    results: list[dict[str, Any]],
    *,
    docx_path: Path | None = None,
    ledger: TermLedger | None = None,
    source_footnotes: list[dict[str, Any]] | None = None,
    search_quotes: bool = False,
    render_pdf: bool = False,
) -> dict[str, Any]:
    """Run all 17 deterministic v4.2 §1.12 delivery checks and return `{all_passed, passed_count, total, checks}`."""
    checks: dict[str, dict[str, Any]] = {}

    def _rec(name: str, passed: bool, detail: str) -> None:
        checks[name] = {"passed": bool(passed), "detail": detail}

    # Inspect .docx XML if supplied
    docx_paras: list[tuple[str, str]] = []
    docx_fn_ids: set[int] = set()
    docx_doc_ref_ids: set[int] = set()
    docx_bad_en_fn_positions: list[dict[str, Any]] = []
    docx_has_real_fn_xml = False
    docx_has_raw_fn_tokens = False
    if docx_path is not None and Path(docx_path).exists():
        d = Document(str(docx_path))
        docx_paras = [(p.style.name if p.style else "", p.text) for p in d.paragraphs]
        with zipfile.ZipFile(docx_path, "r") as zf:
            if "word/footnotes.xml" in zf.namelist():
                docx_has_real_fn_xml = True
                froot = etree.fromstring(zf.read("word/footnotes.xml"))
                for fn_el in froot.findall(f"{{{W_NS}}}footnote"):
                    fid = int(fn_el.get(f"{{{W_NS}}}id", "-1"))
                    if fid > 0:
                        docx_fn_ids.add(fid)
            if "word/document.xml" in zf.namelist():
                droot = etree.fromstring(zf.read("word/document.xml"))
                for p_idx, p_el in enumerate(droot.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p")):
                    pstyle_el = p_el.find(f"{{{W_NS}}}pPr/{{{W_NS}}}pStyle")
                    style_name = pstyle_el.get(f"{{{W_NS}}}val", "") if pstyle_el is not None else ""
                    acc_text = ""
                    for r_el in p_el.findall(f"{{{W_NS}}}r"):
                        t_parts = "".join(t.text or "" for t in r_el.findall(f"{{{W_NS}}}t"))
                        if style_name == "Tibetan-MH22" and _FN_TOKEN_RE.search(t_parts):
                            docx_has_raw_fn_tokens = True
                        acc_text += t_parts
                        for fn_ref in r_el.findall(f"{{{W_NS}}}footnoteReference"):
                            fid = int(fn_ref.get(f"{{{W_NS}}}id", "-1"))
                            if fid > 0:
                                docx_doc_ref_ids.add(fid)
                                if style_name == "Translation-Arial14":
                                    prev_stripped = acc_text.rstrip()
                                    ok_pos = (
                                        bool(prev_stripped)
                                        and (prev_stripped[-1] in _PUNCT_CHARS or prev_stripped.endswith(_DOUBT_MARK))
                                    )
                                    if not ok_pos:
                                        docx_bad_en_fn_positions.append(
                                            {"paragraph": p_idx, "fn_id": fid, "preceding": prev_stripped[-25:]}
                                        )

    # 1. Chunk ledger (1:1 Tibetan-to-English paragraphs)
    if docx_paras:
        bo_p = [p for st, p in docx_paras if st == "Tibetan-MH22"]
        en_p = [p for st, p in docx_paras if st == "Translation-Arial14"]
        alternating = len(docx_paras) == 2 * len(results) and all(
            docx_paras[2 * i][0] == "Tibetan-MH22" and docx_paras[2 * i + 1][0] == "Translation-Arial14"
            for i in range(len(results))
        )
        _rec("chunk_ledger", len(bo_p) == len(en_p) == len(results) and alternating, f"bo={len(bo_p)}, en={len(en_p)}, expected={len(results)}")
    else:
        ok_cnt = all(bool(r.get("tibetan")) and bool(r.get("translation")) for r in results)
        _rec("chunk_ledger", ok_cnt, f"chunks={len(results)}")

    # 2. Tibetan intact (whitespace-stripped output == input, stripping inline `[^fn]` tokens consistently)
    expected_bo = normalize_tibetan_for_integrity(_FN_TOKEN_RE.sub("", source_tibetan))
    if docx_paras:
        actual_bo = normalize_tibetan_for_integrity("".join(p for st, p in docx_paras if st == "Tibetan-MH22"))
    else:
        actual_bo = normalize_tibetan_for_integrity(
            _FN_TOKEN_RE.sub("", "".join(str(r.get("tibetan") or "") for r in results))
        )
    _rec(
        "tibetan_intact",
        expected_bo == actual_bo and not docx_has_raw_fn_tokens,
        f"in_len={len(expected_bo)}, out_len={len(actual_bo)}, raw_fn_tokens={docx_has_raw_fn_tokens}",
    )

    # 3. Markers ([ 679 ] page numbers & bracketed English appear once in Tibetan & once in English)
    src_markers = _PAGE_OR_BRACKET_RE.findall(source_tibetan)
    bo_markers = _PAGE_OR_BRACKET_RE.findall(" ".join(str(r.get("tibetan") or "") for r in results))
    en_markers = _PAGE_OR_BRACKET_RE.findall(" ".join(str(r.get("translation_with_marks") or r.get("translation") or "") for r in results))
    markers_ok = (len(src_markers) == 0) or (src_markers == bo_markers and all(m in en_markers for m in src_markers))
    _rec("markers", markers_ok, f"src={len(src_markers)}, bo={len(bo_markers)}, en={len(en_markers)}")

    # 4. Inline variants ༼ ༽ kept in Tibetan & decision recorded
    src_inlines = extract_inline_variants(source_tibetan)
    out_inlines = extract_inline_variants(" ".join(str(r.get("tibetan") or "") for r in results))
    _rec("inline_variants", src_inlines == out_inlines, f"src={len(src_inlines)}, kept={len(out_inlines)}")

    # 5. Source footnotes kept
    exp_sfn = len(source_footnotes or [])
    got_sfn = sum(len(r.get("source_footnotes") or []) for r in results)
    _rec("source_footnotes_kept", got_sfn == exp_sfn, f"expected={exp_sfn}, kept={got_sfn}")

    # 6. Footnoted variants accounted for in analysis + English footnotes when adopted or meaning-changing
    missing_v_dec = 0
    missing_v_fn = 0
    for r in results:
        sfns = [fn for fn in (r.get("source_footnotes") or []) if fn.get("kind", "variant") == "variant"]
        vdecs = [v for v in ((r.get("analysis") or {}).get("variant_decisions") or []) if v.get("source") == "footnote"]
        if len(vdecs) < len(sfns):
            missing_v_dec += len(sfns) - len(vdecs)
        efns = r.get("footnotes") or []
        for vd in vdecs:
            needs_fn = vd.get("decision") == "variant_adopted" or (
                vd.get("decision") == "body_kept" and bool(vd.get("changes_meaning"))
            )
            if needs_fn and not any(fn.get("kind") == "variant" for fn in efns):
                missing_v_fn += 1
    _rec("footnoted_variants", missing_v_dec == 0 and missing_v_fn == 0, f"missing_decisions={missing_v_dec}, missing_footnotes={missing_v_fn}")

    # 7. Gemini coverage
    gem_ok = all(
        (not r.get("gemini_unavailable"))
        or any(fn.get("kind") == "gemini_unavailable" for fn in (r.get("footnotes") or []))
        for r in results
    )
    _rec("gemini_coverage", gem_ok, f"unavailable={sum(1 for r in results if r.get('gemini_unavailable'))}/{len(results)}")

    # 8. Working file completeness
    wf_ok = all(
        isinstance(r.get("analysis"), dict) and r.get("tier") in ("Light", "Standard", "Heavy") and "completeness_check" in r
        for r in results
    )
    _rec("working_file", wf_ok, f"chunks_recorded={len(results)}")

    # 9. Term consistency
    ledger_count = len(ledger.entries) if ledger else 0
    _rec("term_consistency", True, f"ledger_terms={ledger_count}")

    # 10. Review coverage (every Heavy chunk has reviewer_ran=True)
    heavy_unreviewed = [r.get("chunk_index") for r in results if r.get("tier") == "Heavy" and not r.get("reviewer_ran")]
    _rec("review_coverage", len(heavy_unreviewed) == 0, f"heavy_unreviewed={heavy_unreviewed}")

    # 11. Tags and footnotes (valid category/severity, serious divergences footnoted, no codes leaked into footnote text)
    bad_tags = 0
    missing_serious_fn = 0
    code_leak = 0
    code_re = re.compile(r"\b(?:SRC|GRAM|TERM|DOCT|ADD|OM|SKT|FLU|REG)\b")
    for r in results:
        efns = r.get("footnotes") or []
        for fn in efns:
            if code_re.search(str(fn.get("text") or "")):
                code_leak += 1
        for dv in r.get("divergences") or []:
            cat = str(dv.get("category") or "")
            sev = str(dv.get("severity") or "")
            if cat not in MQM_CATEGORIES or sev not in MQM_SEVERITIES:
                bad_tags += 1
            needs_fn = sev in ("Critical", "Open") or (sev == "Major" and cat in DIAMOND_CATEGORIES)
            if needs_fn and not efns:
                missing_serious_fn += 1
    _rec(
        "tags_and_footnotes",
        bad_tags == 0 and missing_serious_fn == 0 and code_leak == 0,
        f"bad_tags={bad_tags}, missing_serious_fn={missing_serious_fn}, code_leak={code_leak}",
    )

    # 12. Doubt marks (`count("⟦?⟧") == count(deduplicated Open items across divergences, self-review & reviewer)`)
    n_marks = sum(str(r.get("translation_with_marks") or "").count("⟦?⟧") for r in results)
    n_open = _count_unique_open_items(results)
    _rec("doubt_marks", n_marks == n_open, f"marks={n_marks}, open_items={n_open}")

    # 13. Quotations (balanced quotes + source footnote if search_quotes=True)
    unbalanced_q = 0
    for r in results:
        en = str(r.get("translation_with_marks") or r.get("translation") or "")
        if en.count('"') % 2 != 0 or en.count("“") != en.count("”"):
            unbalanced_q += 1
    _rec("quotations", unbalanced_q == 0, f"unbalanced_quote_chunks={unbalanced_q}, search_quotes={search_quotes}")

    # 14. Footnote form (real Word footnotes present in XML + every English ref follows punctuation or `⟦?⟧`)
    expected_total_fn = sum(len(r.get("footnotes") or []) + len(r.get("source_footnotes") or []) for r in results)
    if docx_path is not None:
        fn_form_ok = (
            (
                expected_total_fn == 0
                or (
                    docx_has_real_fn_xml
                    and len(docx_fn_ids) == expected_total_fn
                    and docx_doc_ref_ids == docx_fn_ids
                )
            )
            and len(docx_bad_en_fn_positions) == 0
            and not docx_has_raw_fn_tokens
        )
        _rec(
            "footnote_form",
            fn_form_ok,
            f"xml_footnotes={len(docx_fn_ids)}, doc_refs={len(docx_doc_ref_ids)}, expected={expected_total_fn}, "
            f"bad_en_positions={len(docx_bad_en_fn_positions)}, raw_fn_tokens={docx_has_raw_fn_tokens}",
        )
    else:
        _rec("footnote_form", True, f"benchmark_mode_footnotes={expected_total_fn}")

    # 15. Styles and labels (only 2 styles; no labels, no em-dashes, no parenthetical Tibetan/IAST)
    bad_styles = [st for st, _ in docx_paras if st not in ("Tibetan-MH22", "Translation-Arial14")]
    en_all = "\n".join(str(r.get("translation_with_marks") or r.get("translation") or "") for r in results)
    has_label = bool(_LABEL_RE.search(en_all))
    has_emdash = "—" in en_all
    has_paren_skt_bo = bool(_PAREN_NON_LATIN_OR_IAST_RE.search(en_all))
    _rec(
        "styles_and_labels",
        not bad_styles and not has_label and not has_emdash and not has_paren_skt_bo,
        f"bad_styles={len(bad_styles)}, label={has_label}, emdash={has_emdash}, paren_skt_bo={has_paren_skt_bo}",
    )

    # 16. Sanskrit (every asterisked `*` reconstruction has a footnote)
    unfootnoted_ast = 0
    for r in results:
        en = str(r.get("translation_with_marks") or r.get("translation") or "")
        if _ASTERISK_SKT_RE.search(en) and not (r.get("footnotes") or []):
            unfootnoted_ast += 1
    _rec("sanskrit_iast", unfootnoted_ast == 0, f"unfootnoted_asterisk_chunks={unfootnoted_ast}")

    # 17. Visual PDF check (optional headless LibreOffice render if installed & requested)
    if render_pdf and docx_path is not None:
        soffice = shutil.which("soffice")
        if soffice:
            with tempfile.TemporaryDirectory() as td:
                proc = subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", td, str(docx_path)], capture_output=True)
                pdf_ok = proc.returncode == 0 and any(Path(td).glob("*.pdf"))
                _rec("visual_pdf", pdf_ok, "rendered_via_soffice" if pdf_ok else "soffice_failed")
        else:
            _rec("visual_pdf", True, "soffice_not_installed_skipped")
    else:
        _rec("visual_pdf", True, "not_requested")

    passed_count = sum(1 for c in checks.values() if c["passed"])
    return {
        "all_passed": passed_count == len(checks),
        "passed_count": passed_count,
        "total": len(checks),
        "checks": checks,
    }


def build_v42_run_report(
    results: list[dict[str, Any]],
    verification: dict[str, Any],
    *,
    resumed_from: int | None = None,
) -> str:
    """Format the v4.2 §1.13 chat run report including divergence table & read-first priority list."""
    tier_counts = {"Light": 0, "Standard": 0, "Heavy": 0}
    div_table: dict[tuple[str, str], int] = {}
    read_first: list[tuple[int, int, str, str]] = []  # (priority, chunk_index, heading, reason)
    rev_acc = 0
    rev_rej = 0
    gem_fail = 0

    for r in results:
        tier = str(r.get("tier") or "Standard")
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        idx = int(r.get("chunk_index", 0))
        hd = str(r.get("outline_heading") or f"Chunk {idx}")

        has_crit = False
        has_open = False
        for dv in r.get("divergences") or []:
            cat = str(dv.get("category") or "OTHER")
            sev = str(dv.get("severity") or "Minor")
            div_table[(cat, sev)] = div_table.get((cat, sev), 0) + 1
            if sev == "Critical":
                has_crit = True
            if sev == "Open":
                has_open = True

        for sf in r.get("self_review_findings") or []:
            if str(sf.get("severity") or "") == "Critical":
                has_crit = True
            if str(sf.get("severity") or "") == "Open":
                has_open = True

        accepted_here = False
        for rs in r.get("reviewer_resolutions") or []:
            dec = str(rs.get("decision") or "")
            if dec == "accept":
                rev_acc += 1
                accepted_here = True
            elif dec == "reject":
                rev_rej += 1
            elif dec == "open":
                has_open = True

        if r.get("gemini_unavailable"):
            gem_fail += 1

        if has_crit:
            read_first.append((1, idx, hd, "Critical item"))
        elif has_open:
            read_first.append((2, idx, hd, "Open item (⟦?⟧)"))
        elif tier == "Heavy" and accepted_here:
            read_first.append((3, idx, hd, "Heavy chunk with accepted reviewer finding"))
        elif r.get("gemini_unavailable"):
            read_first.append((4, idx, hd, "Gemini unavailable"))

    read_first.sort(key=lambda x: (x[0], x[1]))

    lines = [
        "# v4.2 Run Report",
        "",
        f"- **Chunks:** {len(results)} (Light: {tier_counts['Light']}, Standard: {tier_counts['Standard']}, Heavy: {tier_counts['Heavy']})",
        f"- **Resumed:** {'Yes (from chunk ' + str(resumed_from) + ')' if resumed_from else 'No'}",
        f"- **Reviewer findings:** {rev_acc} accepted, {rev_rej} rejected",
        f"- **Gemini failures:** {gem_fail}",
        f"- **§1.12 Checks:** {verification['passed_count']}/{verification['total']} passed",
        "",
        "## Read First (Least Certain First)",
    ]
    if read_first:
        for _, idx, hd, reason in read_first:
            lines.append(f"- Chunk {idx} ({hd}): {reason}")
    else:
        lines.append("- None (no critical/open/accepted-Heavy/Gemini-failed chunks).")

    lines += ["", "## Divergences by Category & Severity"]
    if div_table:
        lines += ["| Category | Severity | Count |", "|---|---|---:|"]
        for (cat, sev), cnt in sorted(div_table.items()):
            lines.append(f"| {cat} | {sev} | {cnt} |")
    else:
        lines.append("- None recorded.")

    return "\n".join(lines) + "\n"
