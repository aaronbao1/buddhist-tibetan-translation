"""Offline unit tests for Arm C (`tibetan_workflow.translate.chinese_direct`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tibetan_workflow.llm import backends as B
from tibetan_workflow.translate import chinese_direct as CD


def _make_item(*, punctuation: str = "standard_shad") -> dict[str, Any]:
    return {
        "id": "bo_hard:H2:D4044:01",
        "lang": "bo",
        "work": "D4044",
        "stratum": "B08-pramana",
        "hard_stratum": "H2-scholastic-debate",
        "src": [
            "གལ་ཏེ་ཆོས་གསུམ་པོ་འདི་དག་རང་བཞིན་གྱིས་སྟོང་པ་ཡིན་ནོ་ཞེ་ན།",
            "དེ་ལྟར་ན་རྟེན་ཅིང་འབྲེལ་བར་འབྱུང་བ་མི་འཐད་པར་འགྱུར་རོ།",
            "དེའི་ཕྱིར་བྱང་ཆུབ་སེམས་དཔས་ཤེས་རབ་ཀྱི་ཕ་རོལ་ཏུ་ཕྱིན་པ་བསྒོམ་པར་བྱའོ།",
        ],
        "ctx_prev_src": ["སྔོན་གྱི་ཚིག་དང་པོ།", "སྔོན་གྱི་ཚིག་གཉིས་པ།"],
        "ctx_next_src": ["རྗེས་ཀྱི་ཚིག་དང་པོ།"],
        "work_metadata": {
            "title": "ཚད་མ་རྣམ་འགྲེལ།",
            "byline": "ཆོས་གྲགས།",
            "era": "phyi_dar_classical",
            "collection": "Derge Tengyur",
            "punctuation": punctuation,
        },
    }


def test_zero_opus_guards_on_budget_tier() -> None:
    with pytest.raises(ValueError, match="forbids Opus"):
        CD.assert_zero_opus_models({"argon": "claude-cli:claude-opus-5-5", "flash": "gemini:gemini-3.8-flash@high"})

    with pytest.raises(AssertionError, match="illegally invoked Opus"):
        CD.assert_zero_opus_usage({"calls_by_model": {"claude-cli:claude-opus-5-5": 1}})


def test_tibetan_syllable_coverage_and_lint_rules() -> None:
    item = _make_item()
    good_en = (
        "If one objects that these three phenomena are empty of intrinsic nature, "
        "then dependent origination would become untenable. "
        "Therefore, a bodhisattva should cultivate the perfection of wisdom."
    )
    cov = CD.check_source_coverage_bo(item, good_en)
    assert cov["collapsed"] is False
    assert cov["words_per_syl"] > 0.35
    assert CD.lint_translation_bo(item, good_en) == []

    # Truncated collapse caught cleanly
    short_cov = CD.check_source_coverage_bo(item, "Empty.")
    assert short_cov["collapsed"] is True

    # Linter catches mixed Pāli+Sanskrit, stray Tibetan, unbalanced quotes, calques, missing numeral
    bad_en = 'Gotama taught Nirvāṇa and the bodies of consciousness "unclosed ཆོས'
    flags = CD.lint_translation_bo(item, bad_en)
    rules = {f["rule"] for f in flags}
    assert "mixed_script" in rules
    assert "unbalanced_quotes" in rules
    assert "list_cardinality_mismatch" in rules
    assert "calque_or_contract" in rules


def test_deterministic_revise_guard() -> None:
    item = _make_item()
    draft = "If these three phenomena are empty of nature, dependent origination still holds for the bodhisattva."
    ok, status, _, _ = CD.deterministic_revise_guard(
        item,
        draft,
        "If these three phenomena are empty of intrinsic nature, dependent origination still holds for the bodhisattva.",
    )
    assert ok is True and status == "revised"

    # Rejects newly injected [...] brackets
    ok, status, _, new_br = CD.deterministic_revise_guard(
        item, draft, draft + " [gloss]"
    )
    assert ok is False and status == "rejected_new_brackets" and new_br == ["[gloss]"]

    # Rejects excessive bloat
    ok, status, _, _ = CD.deterministic_revise_guard(item, draft, draft + " extra words " * 20)
    assert ok is False and status == "rejected_word_ratio"


def test_cn_frontier_direct_standard_and_sparse_archaic_c1(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, Any]] = []

    def fake_complete(spec: str, system: str, user: str, **kwargs: Any) -> B.Completion:
        tag = kwargs.get("tag", "")
        calls.append({"spec": spec, "tag": tag, "user": user})
        if tag.startswith("cn-direct-syntax:"):
            return B.Completion(
                text=json.dumps(
                    {
                        "repunctuated_src": "",
                        "hard_compounds": [{"bo": "རྟེན་འབྲེལ", "parse": "dependent origination (pratītyasamutpāda)"}],
                        "discourse_frame": "Objector poses reductio; author replies.",
                        "traps": ["ergative agent on bodhisattva"],
                    }
                ),
                spec=spec,
                input_tokens=150,
                output_tokens=50,
            )
        base_tr = (
            "If one claims these three phenomena are empty of intrinsic nature, "
            "then dependent origination would be untenable. "
            "Therefore, a bodhisattva should cultivate the perfection of wisdom."
        )
        return B.Completion(text=base_tr, spec=spec, input_tokens=200, output_tokens=30)

    monkeypatch.setattr(B, "complete", fake_complete)

    # 1. Standard shad -> C1 does NOT fire (exactly 5 calls: 3 drafts + 1 fusion + 1 audit)
    res_std = CD.translate_chunk_frontier(_make_item(punctuation="standard_shad"), parallel_drafts=False, cache_dir=tmp_path)
    assert res_std["arm"] == "CN-Frontier-Direct"
    assert res_std["calls"] == 5
    assert res_std["routing"]["fire_c1"] is False
    assert res_std["c1_meta"] is None
    assert res_std["status"] == "ok"

    # 2. Sparse archaic punctuation -> C1 DOES fire (6 calls) and injects <syntactic_notes> into fusion
    calls.clear()
    res_sp = CD.translate_chunk_frontier(_make_item(punctuation="sparse_archaic"), parallel_drafts=False, cache_dir=tmp_path)
    assert res_sp["calls"] == 6
    assert res_sp["routing"]["fire_c1"] is True
    assert res_sp["c1_meta"]["status"] == "ok"
    fuse_call = next(c for c in calls if c["tag"].startswith("cn-direct-fuse-"))
    assert "<syntactic_notes>" in fuse_call["user"]


def test_cn_budget_direct_strictly_zero_opus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_complete(spec: str, system: str, user: str, **kwargs: Any) -> B.Completion:
        assert "opus" not in spec.lower(), f"Budget tier illegally called {spec}"
        return B.Completion(
            text=(
                "If one claims these three phenomena are empty of intrinsic nature, "
                "then dependent origination would be untenable. "
                "Therefore, a bodhisattva should cultivate the perfection of wisdom."
            ),
            spec=spec,
            input_tokens=180,
            output_tokens=28,
        )

    monkeypatch.setattr(B, "complete", fake_complete)
    res = CD.translate_chunk_budget(_make_item(), parallel_drafts=False, cache_dir=tmp_path)
    assert res["arm"] == "CN-Budget-Direct"
    assert res["opus_calls"] == 0
    assert res["calls"] == 3  # 2 drafts (argon + flash) + 1 fusion; clean bypass skips repair!
    assert res["guard"]["status"] == "clean_bypass"
    assert all("opus" not in m.lower() for m in res["calls_by_model"])
