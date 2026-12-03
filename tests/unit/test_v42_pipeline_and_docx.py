"""Offline unit tests for Arm B (Tibetan v4.2 pipeline, ledger/workfile, real Word .docx & 17 §1.12 checks)."""

from __future__ import annotations

import datetime as dt
import json
import zipfile
from pathlib import Path
from typing import Any

import pytest
from docx import Document
from lxml import etree

from tibetan_workflow.export.docx_v42 import (
    W_NS,
    build_v42_run_report,
    export_v42_docx,
    format_v42_filename,
    verify_v42_deliverable,
)
from tibetan_workflow.llm import backends as B
from tibetan_workflow.segment.tibetan_chunker import SourceFootnote
from tibetan_workflow.translate.v42_pipeline import (
    TermLedger,
    V42RunConfig,
    assign_effort_tier,
    extract_pure_english,
    run_v42_document,
    translate_chunk_v42,
)


def test_assign_effort_tier_observable_signals() -> None:
    # Light: plain prose, no major divergence, no new ledger terms
    t, _ = assign_effort_tier({"unit_type": "prose"}, [], [], [])
    assert t == "Light"

    # Standard: quotation or major divergence or new ledger term
    t, _ = assign_effort_tier({"unit_type": "prose", "quotations": [{"span_bo": "x"}]}, [], [], [])
    assert t == "Standard"
    t, _ = assign_effort_tier({"unit_type": "prose"}, [{"category": "TERM", "severity": "Major"}], [], [])
    assert t == "Standard"

    # Heavy: verse, objection_reply, ambiguous_parses, Critical/Open, footnoted variant adopted, gemini_unavailable
    for kwargs in (
        {"analysis": {"unit_type": "verse"}, "divergences": []},
        {"analysis": {"unit_type": "objection_reply"}, "divergences": []},
        {"analysis": {"unit_type": "prose", "ambiguous_parses": [{"span_bo": "x"}]}, "divergences": []},
        {"analysis": {"unit_type": "prose"}, "divergences": [{"category": "DOCT", "severity": "Critical"}]},
        {"analysis": {"unit_type": "prose"}, "divergences": [{"category": "GRAM", "severity": "Open"}]},
        {
            "analysis": {
                "unit_type": "prose",
                "variant_decisions": [{"source": "footnote", "decision": "variant_adopted"}],
            },
            "divergences": [],
        },
    ):
        t, _ = assign_effort_tier(kwargs["analysis"], kwargs["divergences"], [], [])
        assert t == "Heavy"

    t, _ = assign_effort_tier({"unit_type": "prose"}, [], [], [], gemini_unavailable=True)
    assert t == "Heavy"


def test_v42_pipeline_two_separate_opus_calls_and_reviewer_isolation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, Any]] = []

    def fake_complete(spec: str, system: str, user: str, **kwargs: Any) -> B.Completion:
        tag = kwargs.get("tag", "")
        calls.append({"spec": spec, "system": system, "user": user, "tag": tag})

        if tag.startswith("v42-analyse:"):
            payload = {
                "unit_type": "objection_reply",
                "quotations": [{"span_bo": "ཆོས་ཐམས་ཅད་སྟོང་པའོ།", "speaker": "opponent", "named_source": ""}],
                "sentence_parses": [{"n": 1, "agent": "opponent", "object": "emptiness", "main_verb": "asserts", "connectives": "ཞེ་ན"}],
                "ambiguous_parses": [],
                "entities": [{"bo": "ཆོས", "kind": "term", "ledger_en": "", "skt": "dharma", "needs_footnote": True}],
                "variant_decisions": [
                    {
                        "source": "footnote",
                        "footnote_id": "fn1",
                        "body": "བསྒོམ",
                        "variant": "སྒོམ",
                        "decision": "body_kept",
                        "changes_meaning": False,
                        "body_meaning": "to cultivate",
                        "variant_meaning": "to cultivate",
                        "reason": "spelling only",
                    }
                ],
                "emendations": [],
                "unresolved_terms": [],
            }
            return B.Completion(text=json.dumps(payload), spec=spec, input_tokens=200, output_tokens=100)

        if tag.startswith("v42-claude-draft:"):
            return B.Completion(
                text='If one objects, "All phenomena are empty," we reply that dependent arising holds.',
                spec=spec,
                input_tokens=250,
                output_tokens=40,
            )

        if tag.startswith("v42-gemini-"):
            return B.Completion(
                text='If someone says, "All dharmas are empty," then dependent origination still obtains.',
                spec=spec,
                input_tokens=180,
                output_tokens=60,
                meta={"thoughts_tokens": 30},
            )

        if tag.startswith("v42-merge:"):
            payload = {
                "divergences": [
                    {
                        "span_bo": "ཆོས",
                        "claude": "phenomena",
                        "gemini": "dharmas",
                        "category": "TERM",
                        "severity": "Major",
                        "resolution": "claude",
                        "chosen": "phenomena",
                        "reason": "Standard Madhyamaka rendering in this treatise.",
                    }
                ],
                "completeness_check": [{"clause_bo": "གལ་ཏེ་...", "status": "ok", "note": ""}],
                "self_review_findings": [],
                "merged_english": 'If an objector says, "All phenomena are empty," we reply that dependent arising still holds.',
                "footnotes": [
                    {
                        "anchor_after": "phenomena are empty,",
                        "text": "The Tibetan chos is rendered 'phenomena' (Claude) rather than 'dharmas' (Gemini) to maintain plain running English.",
                        "kind": "divergence",
                    }
                ],
                "new_ledger_entries": [{"bo": "ཆོས", "en": "phenomena", "skt": "dharma", "note": ""}],
            }
            return B.Completion(text=json.dumps(payload), spec=spec, input_tokens=400, output_tokens=150)

        if tag.startswith("v42-reviewer:"):
            # Reviewer reports 1 finding
            payload = {
                "findings": [
                    {
                        "span_bo": "རྟེན་འབྲེལ",
                        "span_en": "dependent arising",
                        "category": "FLU",
                        "severity": "Minor",
                        "explanation": "Minor wording polish.",
                        "suggested_fix": "dependent origination",
                    }
                ]
            }
            return B.Completion(text=json.dumps(payload), spec=spec, input_tokens=150, output_tokens=60)

        if tag.startswith("v42-resolve-review:"):
            payload = {
                "resolutions": [{"finding_idx": 0, "decision": "reject", "reason": "Dependent arising is standard and faithful."}],
                "final_english": 'If an objector says, "All phenomena are empty," we reply that dependent arising still holds.',
                "added_footnotes": [],
            }
            return B.Completion(text=json.dumps(payload), spec=spec, input_tokens=200, output_tokens=80)

        raise AssertionError(f"Unexpected tag: {tag}")

    monkeypatch.setattr(B, "complete", fake_complete)
    item = {
        "id": "bo:v42:1",
        "lang": "bo",
        "src": ["གལ་ཏེ་ཆོས་ཐམས་ཅད་སྟོང་པའོ་ཞེ་ན། རྟེན་འབྲེལ་འཐད་དོ།"],
        "outline_heading": "དང་པོ་བརྟག་པ།",
        "ctx_prev_chunks": ["སྔོན་གྱི་དུམ་བུ།"],
        "source_footnotes": [{"id": "fn1", "text": "P: སྒོམ།", "kind": "variant"}],
    }
    cfg = V42RunConfig(short_name="test-text", cache_dir=tmp_path)
    ledger = TermLedger()
    rec = translate_chunk_v42(item, config=cfg, ledger=ledger, chunk_index=1, parallel_witnesses=False)

    # Verify separate Opus parse + independent draft + Gemini @high + merge + reviewer + resolve = 6 calls
    tags = [c["tag"] for c in calls]
    assert any(t.startswith("v42-analyse:") for t in tags)
    assert any(t.startswith("v42-claude-draft:") for t in tags)
    assert any(t.startswith("v42-gemini-") for t in tags)
    assert any(t.startswith("v42-merge:") for t in tags)
    assert any(t.startswith("v42-reviewer:") for t in tags)
    assert any(t.startswith("v42-resolve-review:") for t in tags)

    # Verify Gemini call used empty systemInstruction & exact Part 3.1 prompt (no footnotes / no English)
    gem_call = next(c for c in calls if c["tag"].startswith("v42-gemini-"))
    assert gem_call["spec"] == "gemini:gemini-4-argon@high"
    assert gem_call["system"] == ""
    assert "P: སྒོམ།" not in gem_call["user"]
    assert "Translate the Tibetan passage given at the end into English." in gem_call["user"]

    # Verify strict reviewer isolation (§1.7): NO Claude draft, NO Gemini draft, NO footnotes!
    rev_call = next(c for c in calls if c["tag"].startswith("v42-reviewer:"))
    assert "dharmas" not in rev_call["user"]
    assert "Claude" not in rev_call["user"]
    assert "Gemini" not in rev_call["user"]
    assert "P: སྒོམ།" not in rev_call["user"]

    assert rec["tier"] == "Heavy"
    assert rec["reviewer_ran"] is True
    assert "ཆོས" in ledger.entries
    assert rec["status"] == "ok"


def test_v42_gemini_unavailable_forces_heavy_and_adds_footnote(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_complete(spec: str, system: str, user: str, **kwargs: Any) -> B.Completion:
        tag = kwargs.get("tag", "")
        if tag.startswith("v42-gemini-"):
            raise B.BackendError("simulated Gemini outage")
        if tag.startswith("v42-analyse:"):
            return B.Completion(text=json.dumps({"unit_type": "prose"}), spec=spec)
        if tag.startswith("v42-claude-draft:"):
            return B.Completion(text="Thus have I heard.", spec=spec)
        if tag.startswith("v42-merge:"):
            return B.Completion(
                text=json.dumps(
                    {
                        "divergences": [],
                        "completeness_check": [{"clause_bo": "འདི་སྐད", "status": "ok", "note": ""}],
                        "self_review_findings": [],
                        "merged_english": "Thus have I heard.⟦?⟧",
                        "footnotes": [],
                        "new_ledger_entries": [],
                    }
                ),
                spec=spec,
            )
        if tag.startswith("v42-reviewer:"):
            return B.Completion(text=json.dumps({"findings": []}), spec=spec)
        raise AssertionError(tag)

    monkeypatch.setattr(B, "complete", fake_complete)
    item = {"id": "bo:outage:1", "lang": "bo", "src": ["འདི་སྐད་བདག་གིས་ཐོས་པ།"]}
    rec = translate_chunk_v42(item, config=V42RunConfig(cache_dir=tmp_path), parallel_witnesses=False)
    assert rec["gemini_unavailable"] is True
    assert rec["tier"] == "Heavy"
    assert rec["reviewer_ran"] is True
    assert any(fn["kind"] == "gemini_unavailable" for fn in rec["footnotes"])
    # Pure English strips ⟦?⟧ while translation_with_marks keeps it
    assert "⟦?⟧" not in rec["translation"]
    assert "⟦?⟧" in rec["translation_with_marks"]
    assert extract_pure_english("Thus have I heard.⟦?⟧[^1]") == "Thus have I heard."


def test_v42_document_resume_docx_footnotes_and_17_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake_complete(spec: str, system: str, user: str, **kwargs: Any) -> B.Completion:
        tag = kwargs.get("tag", "")
        if tag.startswith("v42-analyse:"):
            return B.Completion(
                text=json.dumps(
                    {
                        "unit_type": "prose",
                        "quotations": [],
                        "sentence_parses": [{"n": 1, "agent": "I", "object": "this", "main_verb": "heard", "connectives": ""}],
                        "ambiguous_parses": [],
                        "entities": [],
                        "variant_decisions": [
                            {
                                "source": "footnote",
                                "footnote_id": "fn1",
                                "body": "ཐོས",
                                "variant": "ཐོས་པ",
                                "decision": "spelling_only",
                                "changes_meaning": False,
                                "body_meaning": "heard",
                                "variant_meaning": "heard",
                                "reason": "orthographic only",
                            }
                        ]
                        if "P: ཐོས་པ།" in user
                        else [],
                        "emendations": [],
                        "unresolved_terms": [],
                    }
                ),
                spec=spec,
            )
        if tag.startswith("v42-claude-draft:"):
            return B.Completion(
                text=(
                    "Thus have I heard at one time [ 679 ].\nLine two of passage."
                    if tag.endswith(":ch001")
                    else "The Blessed One dwelt at Śrāvastī."
                ),
                spec=spec,
            )
        if tag.startswith("v42-gemini-"):
            return B.Completion(
                text=(
                    "Thus have I heard at one time [ 679 ].\nLine two of passage."
                    if tag.endswith(":ch001")
                    else "The Blessed One dwelt at Śrāvastī."
                ),
                spec=spec,
            )
        if tag.startswith("v42-merge:"):
            has_marker = tag.endswith(":ch001")
            eng = "Thus have I heard at one time [ 679 ].\nLine two of passage." if has_marker else "The Blessed One dwelt at Śrāvastī."
            fns = (
                [{"anchor_after": "at one time [ 679 ].", "text": "The Tibetan phrase follows standard opening formula.", "kind": "term"}]
                if has_marker
                else []
            )
            return B.Completion(
                text=json.dumps(
                    {
                        "divergences": [],
                        "completeness_check": [{"clause_bo": "c1", "status": "ok", "note": ""}],
                        "self_review_findings": [],
                        "merged_english": eng,
                        "footnotes": fns,
                        "new_ledger_entries": [{"bo": "བཅོམ་ལྡན་འདས", "en": "Blessed One", "skt": "Bhagavat", "note": ""}],
                    }
                ),
                spec=spec,
            )
        if tag.startswith("v42-reviewer:"):
            return B.Completion(text=json.dumps({"findings": []}), spec=spec)
        raise AssertionError(tag)

    monkeypatch.setattr(B, "complete", fake_complete)
    src_text = (
        "འདི་སྐད་བདག་གིས་རྔོས་ ༼ དངོས ༽ ཐོས་པ་དུས་གཅིག་ན [ 679 ]།\n\n"
        "བཅོམ་ལྡན་འདས་མཉན་ཡོད་ན་བཞུགས་སོ།།"
    )
    sfns = [SourceFootnote(id="fn1", text="P: ཐོས་པ།", char_offset=18, kind="variant")]
    cfg = V42RunConfig(short_name="Hevajra-sadhana", cache_dir=tmp_path / "cache", work_dir=tmp_path / "work")

    run1 = run_v42_document(src_text, config=cfg, source_footnotes=sfns)
    assert len(run1["results"]) == 2
    assert run1["ledger_path"].exists()
    assert run1["work_path"].exists()

    # Export real Word .docx
    fname = format_v42_filename("Hevajra-sadhana", dt.datetime(2026, 10, 22, 15, 40))
    assert fname == "2026-10-22-15.40PM-Hevajra-sadhana-bo-en.docx"
    docx_path = tmp_path / fname
    exp = export_v42_docx(run1["results"], docx_path)
    assert docx_path.exists()
    assert exp["n_chunks"] == 2
    assert exp["n_tibetan_footnotes"] == 1
    assert exp["n_english_footnotes"] == 1

    # Inspect .docx XML directly: styles, line breaks, and real Word footnotes
    doc = Document(str(docx_path))
    assert [p.style.name for p in doc.paragraphs] == [
        "Tibetan-MH22",
        "Translation-Arial14",
        "Tibetan-MH22",
        "Translation-Arial14",
    ]
    with zipfile.ZipFile(docx_path, "r") as zf:
        assert "word/footnotes.xml" in zf.namelist()
        fn_root = etree.fromstring(zf.read("word/footnotes.xml"))
        real_fns = [el for el in fn_root.findall(f"{{{W_NS}}}footnote") if int(el.get(f"{{{W_NS}}}id", "0")) > 0]
        assert len(real_fns) == 2
        doc_xml = zf.read("word/document.xml").decode("utf-8")
        assert "w:footnoteReference" in doc_xml
        assert "<w:br/>" in doc_xml
        rels_xml = zf.read("word/_rels/document.xml.rels").decode("utf-8")
        assert "footnotes.xml" in rels_xml

    # All 17 §1.12 deterministic checks MUST pass
    verif = verify_v42_deliverable(
        src_text,
        run1["results"],
        docx_path=docx_path,
        ledger=run1["ledger"],
        source_footnotes=[fn.to_dict() for fn in sfns],
    )
    assert verif["all_passed"] is True, verif["checks"]
    assert verif["passed_count"] == 17

    report = build_v42_run_report(run1["results"], verif, resumed_from=run1["resumed_from"])
    assert "17/17 passed" in report

    # Resume check: re-running with same Tibetan resumes with 0 extra LLM calls
    run2 = run_v42_document(src_text, config=cfg, source_footnotes=sfns, resume=True)
    assert run2["resumed_from"] == 3

    # Tampered Tibetan refuses resume and forks a fresh working file (§1.14)
    tampered_text = src_text.replace("བཞུགས་སོ", "བཞུགས་པའོ")
    run3 = run_v42_document(tampered_text, config=cfg, source_footnotes=sfns, resume=True)
    assert run3["resumed_from"] is None
    assert run3["work_path"] != run1["work_path"]

    # Negative check: em-dash & code leak caught by §1.12 verifier
    bad_results = [dict(run1["results"][0], translation_with_marks="Thus — heard.", footnotes=[{"text": "GRAM error", "kind": "divergence"}])]
    bad_verif = verify_v42_deliverable(src_text, bad_results)
    assert bad_verif["checks"]["styles_and_labels"]["passed"] is False
    assert bad_verif["checks"]["tags_and_footnotes"]["passed"] is False
    assert bad_verif["checks"]["tibetan_intact"]["passed"] is False


def test_v42_fused_parse_draft_toggle_reduces_opus_calls(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tags: list[str] = []

    def fake_complete(spec: str, system: str, user: str, **kwargs: Any) -> B.Completion:
        tag = kwargs.get("tag", "")
        tags.append(tag)
        if tag.startswith("v42-analyse-draft:"):
            return B.Completion(
                text=json.dumps({"unit_type": "prose", "claude_draft": "Thus have I heard."}),
                spec=spec,
            )
        if tag.startswith("v42-gemini-"):
            return B.Completion(text="Thus have I heard.", spec=spec)
        if tag.startswith("v42-merge:"):
            return B.Completion(
                text=json.dumps(
                    {
                        "divergences": [],
                        "completeness_check": [{"clause_bo": "c1", "status": "ok", "note": ""}],
                        "self_review_findings": [],
                        "merged_english": "Thus have I heard.",
                        "footnotes": [],
                        "new_ledger_entries": [],
                    }
                ),
                spec=spec,
            )
        raise AssertionError(tag)

    monkeypatch.setattr(B, "complete", fake_complete)
    item = {"id": "bo:fused:1", "lang": "bo", "src": ["འདི་སྐད་བདག་གིས་ཐོས་པ།"]}
    cfg = V42RunConfig(fuse_parse_and_draft=True, cache_dir=tmp_path)
    rec = translate_chunk_v42(item, config=cfg, chunk_index=1, parallel_witnesses=False)
    assert rec["calls"] == 3  # fused parse+draft + gemini + merge (Light chunk, not 10th)
    assert not any(t.startswith("v42-claude-draft:") for t in tags)
    assert rec["tier"] == "Light"
    assert rec["reviewer_ran"] is False


def test_docx_v42_verifier_regressions_anchor_syllable_tokens_markers_and_punct(tmp_path: Path) -> None:
    """Regression tests for all 4 defects caught in independent verification (#27):
    1. `anchor_syllable_idx` placement inside Tibetan paragraph (not dumped at end).
    2. Raw `[^fn1]` markdown tokens stripped cleanly from `.docx` Tibetan paragraphs.
    3. `_PAGE_OR_BRACKET_RE` ignores `[^fn1]` so Check #3 (`markers`) passes.
    4. `_place_after_punctuation` advances past mid-sentence anchor to punctuation (or `⟦?⟧`),
       and Check #14 (`footnote_form`) enforces punctuation placement in `word/document.xml`.
    """
    src_tib = "འདི་སྐད་བདག་གིས་[^fn1] ཐོས་པ་དུས་གཅིག་ན་བཞུགས་སོ།"
    results = [
        {
            "chunk_index": 1,
            "tibetan": src_tib,
            "translation": "Then the Blessed One spoke clearly. Here is an open point.",
            "translation_with_marks": "Then the Blessed One spoke clearly. Here is an open point.⟦?⟧",
            "analysis": {
                "unit_type": "prose",
                "variant_decisions": [
                    {"source": "footnote", "footnote_id": "fn1", "decision": "spelling_only", "changes_meaning": False},
                    {"source": "footnote", "footnote_id": "fn2", "decision": "spelling_only", "changes_meaning": False},
                ],
            },
            "divergences": [{"category": "GRAM", "severity": "Open"}],
            "completeness_check": [{"clause_bo": "c1", "status": "ok", "note": ""}],
            "tier": "Heavy",
            "reviewer_ran": True,
            "gemini_unavailable": False,
            "source_footnotes": [
                # Token-anchored footnote (via [^fn1])
                {"id": "fn1", "text": "P: བདག", "kind": "variant"},
                # Pedurma-style anchor_syllable_idx (no char_offset!) targeting syllable index 4 (`ཐོས`)
                {"id": "fn2", "anchor_syllable_idx": 4, "text": "N: ཐོས།", "kind": "variant"},
            ],
            "footnotes": [
                # Mid-sentence anchor WITHOUT punctuation -> must advance to after `clearly.`!
                {"anchor_after": "the Blessed One", "text": "Standard epithet for Bhagavat.", "kind": "term"},
                # Doubt-mark anchor -> must attach right after `⟦?⟧`!
                {"anchor_after": "open point.⟦?⟧", "text": "Both readings are grammatically possible.", "kind": "open"},
            ],
        }
    ]

    docx_path = tmp_path / "regressions.docx"
    export_v42_docx(results, docx_path)

    # Inspect word/document.xml directly
    with zipfile.ZipFile(docx_path, "r") as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8")
        assert "[^fn1]" not in doc_xml
        droot = etree.fromstring(doc_xml.encode("utf-8"))
        paras = droot.findall(f".//{{{W_NS}}}body/{{{W_NS}}}p")
        assert len(paras) == 2

        # Check Tibetan paragraph: fn1 right after `གིས་`, fn2 right after `ཐོས་` (NOT at paragraph end!)
        bo_segments: list[tuple[str, int]] = []
        acc = ""
        for r_el in paras[0].findall(f"{{{W_NS}}}r"):
            acc += "".join(t.text or "" for t in r_el.findall(f"{{{W_NS}}}t"))
            for fn_ref in r_el.findall(f"{{{W_NS}}}footnoteReference"):
                bo_segments.append((acc, int(fn_ref.get(f"{{{W_NS}}}id", "0"))))
        assert len(bo_segments) == 2
        assert bo_segments[0][0].endswith("གིས་")
        assert bo_segments[1][0].endswith("ཐོས")
        assert bo_segments[1][0] != acc  # NOT dumped at the end of paragraph

        # Check English paragraph: mid-sentence anchor advanced to after `clearly.`, second right after `⟦?⟧`
        en_segments: list[tuple[str, int]] = []
        acc_en = ""
        for r_el in paras[1].findall(f"{{{W_NS}}}r"):
            acc_en += "".join(t.text or "" for t in r_el.findall(f"{{{W_NS}}}t"))
            for fn_ref in r_el.findall(f"{{{W_NS}}}footnoteReference"):
                en_segments.append((acc_en, int(fn_ref.get(f"{{{W_NS}}}id", "0"))))
        assert len(en_segments) == 2
        assert en_segments[0][0].endswith("clearly.")
        assert en_segments[1][0].endswith("⟦?⟧")

    verif = verify_v42_deliverable(
        src_tib,
        results,
        docx_path=docx_path,
        source_footnotes=results[0]["source_footnotes"],
    )
    assert verif["all_passed"] is True, verif["checks"]
    assert verif["checks"]["markers"]["passed"] is True
    assert verif["checks"]["tibetan_intact"]["passed"] is True
    assert verif["checks"]["footnote_form"]["passed"] is True

    # Edge case (#31): unpunctuated anchor before `⟦?⟧` must NOT split `⟦?⟧` on its internal `?`
    from tibetan_workflow.export.docx_v42 import _place_after_punctuation

    s_doubt = "Then the Blessed One spoke⟦?⟧ clearly."
    off = _place_after_punctuation(s_doubt, "the Blessed One")
    assert s_doubt[:off] == s_doubt  # advanced past `⟦?⟧` to `clearly.`
    assert "⟦?⟧" in s_doubt[:off]


def test_docx_v42_check12_counts_deduplicated_self_review_and_reviewer_open_items() -> None:
    """Regression test (#61/#75): Check #12 sums deduplicated Open items across divergences,
    self_review_findings, and reviewer_resolutions (without double-counting overlapping spans).
    """
    src_tib = "འདི་སྐད་བདག་གིས་ཐོས་པ་དུས་གཅིག་ན།"
    results = [
        {
            "chunk_index": 1,
            "tibetan": src_tib,
            "translation": "Thus have I heard at one time.",
            "translation_with_marks": "Thus⟦?⟧ have I heard⟦?⟧ at one time.",
            "analysis": {"unit_type": "prose"},
            "divergences": [{"span_bo": "འདི་སྐད", "category": "GRAM", "severity": "Open"}],
            "self_review_findings": [{"span_bo": "ཐོས་པ", "category": "TERM", "severity": "Open"}],
            "reviewer_findings": [{"span_bo": "བདག་གིས་ཐོས་པ", "category": "SRC", "severity": "Open"}],
            "reviewer_resolutions": [{"finding_idx": 0, "decision": "open", "reason": "same span as self_review"}],
            "completeness_check": [{"clause_bo": "c1", "status": "ok"}],
            "tier": "Heavy",
            "reviewer_ran": True,
            "gemini_unavailable": False,
            "source_footnotes": [],
            "footnotes": [
                {"anchor_after": "Thus⟦?⟧", "text": "Open reading 1.", "kind": "open"},
                {"anchor_after": "heard⟦?⟧", "text": "Open reading 2.", "kind": "open"},
            ],
        }
    ]
    verif = verify_v42_deliverable(src_tib, results)
    assert verif["checks"]["doubt_marks"]["passed"] is True
    assert verif["checks"]["doubt_marks"]["detail"] == "marks=2, open_items=2"




