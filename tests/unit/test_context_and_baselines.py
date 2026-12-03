"""Offline unit tests for Tibetan context builders and Arm A baselines."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tibetan_workflow.clients import dharmamitra_bo as DM
from tibetan_workflow.context.chunk_context import (
    build_bidirectional_context,
    build_src10_context,
    build_v42_gemini_prompt,
    prepare_v42_gemini_inputs,
)
from tibetan_workflow.llm import backends as B
from tibetan_workflow.translate.baselines import BASELINE_ARMS, run_baseline_arm


def _sample_item() -> dict[str, Any]:
    return {
        "id": "bo_test:D4017:01",
        "lang": "bo",
        "work": "D4017",
        "stratum": "B05-madhyamaka",
        "hard_stratum": "H2-scholastic-debate",
        "src": [
            "གལ་ཏེ་ཆོས་ཐམས་ཅད་རང་བཞིན་གྱིས་སྟོང་པ་ཡིན་ནོ་ཞེ་ན།",
            "དེ་ལྟར་ན་རྟེན་ཅིང་འབྲེལ་བར་འབྱུང་བ་མི་འཐད་པར་འགྱུར་རོ།",
        ],
        "src_annotated": "གལ་ཏེ་ཆོས་ཐམས་ཅད་རྔོས་ ༼ དངོས ༽ པོས་སྟོང་པ་[^fn1] ཡིན་ནོ་ཞེ་ན། དེ་ལྟར་ན་རྟེན་འབྲེལ་མི་འཐད་དོ།",
        "ctx_prev_src": ["སྔོན་གྱི་ཚིག་དང་པོ།", "སྔོན་གྱི་ཚིག་གཉིས་པ།"],
        "ctx_next_src": ["རྗེས་ཀྱི་ཚིག་དང་པོ།"],
        "ctx_prev_chunks": ["སྔོན་གྱི་དུམ་བུ་དང་པོ།", "སྔོན་གྱི་དུམ་བུ་གཉིས་པ།"],
        "outline_heading": "གཉིས་པ་རང་བཞིན་བརྟག་པ།",
        "source_footnotes": [{"id": "fn1", "text": "P: སྟོང་།", "kind": "variant"}],
        "work_metadata": {
            "title": "དབུ་མ་རྩ་བའི་ཤེས་རབ།",
            "byline": "ཀླུ་སྒྲུབ།",
            "era": "phyi_dar_classical",
            "collection": "Derge Tengyur",
            "punctuation": "standard_shad",
        },
    }


def test_v42_gemini_prompt_is_byte_identical_to_part_3_1() -> None:
    expected = (
        "The following Tibetan is from a Hevajra sādhana. "
        "Translate the Tibetan passage given at the end into English. "
        "Translate every word and sentence; do not skip or summarize. "
        "Put all Sanskrit words in IAST. "
        "Output only the English translation of the passage.\n\n"
        "Outline heading above the passage. Context only; do not translate it:\n"
        "གཉིས་པ།\n\n"
        "Tibetan immediately before the passage. Context only; do not translate it:\n"
        "སྔོན་ཚིག།\n\n"
        "Passage to translate:\n"
        "འདི་སྐད་བདག་གིས་ཐོས་པ།"
    )
    got = build_v42_gemini_prompt("འདི་སྐད་བདག་གིས་ཐོས་པ།", h="གཉིས་པ།", c="སྔོན་ཚིག།", genre="a Hevajra sādhana")
    assert got == expected


def test_v42_gemini_inputs_strip_footnote_refs_and_keep_inline_variants() -> None:
    item = _sample_item()
    inp = prepare_v42_gemini_inputs(item)
    assert "[^fn1]" not in inp["t"]
    assert "༼ དངོས ༽" in inp["t"]
    assert "P: སྟོང་།" not in inp["prompt"]
    assert inp["h"] == "གཉིས་པ་རང་བཞིན་བརྟག་པ།"
    assert "སྔོན་གྱི་དུམ་བུ་དང་པོ།" in inp["c"]


def test_bidirectional_and_src10_context_format() -> None:
    item = _sample_item()
    src10 = build_src10_context(item)
    assert "<preceding_source>" in src10
    assert "<following_source>" not in src10

    bidir = build_bidirectional_context(item)
    assert "<work_metadata>" in bidir
    assert "Madhyamaka" in bidir
    assert "<preceding_source>" in bidir
    assert "<following_source>" in bidir
    assert "རྗེས་ཀྱི་ཚིག་དང་པོ།" in bidir


def test_arm_a_baselines_end_to_end_mocked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    item = _sample_item()
    seen_calls: list[tuple[str, str]] = []

    def fake_complete(spec: str, system: str, user: str, **kwargs: Any) -> B.Completion:
        seen_calls.append((spec, user))
        return B.Completion(
            text="If someone says all phenomena are empty of intrinsic nature, then dependent arising would be untenable.",
            spec=spec,
            input_tokens=150,
            output_tokens=20,
        )

    def fake_dm(text: str, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        return (
            "If all phenomena are empty by nature, dependent origination fails.",
            {"model": "dharmamitra:cat-translate", "status": "ok", "calls": 1, "calls_by_model": {"dharmamitra:cat-translate": 1}, "split_fallback": False},
        )

    monkeypatch.setattr(B, "complete", fake_complete)
    monkeypatch.setattr(DM, "translate_tibetan", fake_dm)

    for arm in ("baseline@dm", "0shot@flash", "src10@argon", "0shot@sonnet", "M0"):
        assert arm in BASELINE_ARMS
        rec = run_baseline_arm(arm, item, cache_dir=tmp_path, dm_cache_dir=tmp_path)
        assert rec["id"] == item["id"]
        assert rec["arm"] == arm
        assert rec["status"] == "ok"
        assert rec["calls"] == 1
        assert rec["syllables_src"] > 0
        assert rec["words_per_syl"] > 0

    # 0shot@flash must NOT include <preceding_source>; src10@argon and M0 MUST include it
    flash_user = next(u for sp, u in seen_calls if "flash" in sp)
    argon_user = next(u for sp, u in seen_calls if "argon" in sp)
    opus_user = next(u for sp, u in seen_calls if "opus" in sp)
    assert "<preceding_source>" not in flash_user
    assert "<preceding_source>" in argon_user
    assert "<preceding_source>" in opus_user
