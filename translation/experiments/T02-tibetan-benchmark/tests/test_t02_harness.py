"""Offline unit tests for T02 benchmark harness (`run_arms`, `run_v42_doc_showcase`, `run_eval`, `analyze`)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

T02_DIR = Path(__file__).resolve().parents[1]
REPO = T02_DIR.parents[2]
PIPELINE_SRC = REPO / "pipeline" / "src"
EVAL_SRC = REPO.parent / "eval" / "src"
for p in (str(T02_DIR), str(PIPELINE_SRC), str(EVAL_SRC)):
    if p not in sys.path:
        sys.path.insert(0, p)

import analyze as T02_ANALYZE  # noqa: E402
import run_arms as T02_ARMS  # noqa: E402
import run_eval as T02_EVAL  # noqa: E402
import run_v42_doc_showcase as T02_DOC  # noqa: E402
from tibetan_workflow.clients import dharmamitra_bo as DM  # noqa: E402
from tibetan_workflow.llm import backends as B  # noqa: E402


def _mock_items() -> list[dict[str, Any]]:
    return [
        {
            "id": "bo_hard:H2:D4044:01",
            "lang": "bo",
            "work": "D4044",
            "group": "D4044",
            "split": "bo-hard-v1",
            "stratum": "B08-pramana",
            "hard_stratum": "H2-scholastic-debate",
            "src": ["གལ་ཏེ་ཆོས་ཐམས་ཅད་སྟོང་པའོ་ཞེ་ན།", "རྟེན་འབྲེལ་མི་འཐད་པར་འགྱུར་རོ།"],
            "src_annotated": ["གལ་ཏེ་ཆོས་ཐམས་ཅད་སྟོང་པའོ་ཞེ་ན།", "རྟེན་འབྲེལ་མི་འཐད་པར་འགྱུར་རོ།"],
            "ctx_prev_src": ["སྔོན་གྱི་ཚིག།"],
            "ctx_next_src": ["རྗེས་ཀྱི་ཚིག།"],
            "ctx_prev_chunks": ["སྔོན་གྱི་དུམ་བུ།"],
            "outline_heading": "དང་པོ།",
            "source_footnotes": [],
            "work_metadata": {"title": "ཚད་མ།", "punctuation": "standard_shad"},
            "ref": ["If all phenomena are empty, then dependent origination would be untenable."],
        },
        {
            "id": "bo_hard:H5:D1149:01",
            "lang": "bo",
            "work": "D1149",
            "group": "D1149",
            "split": "bo-hard-v1",
            "stratum": "B09-stotra",
            "hard_stratum": "H5-verse-gatha",
            "in_verse": True,
            "src": ["སངས་རྒྱས་ལ་ཕྱག་འཚལ་ལོ། །", "གང་ཞིག་ཐུགས་རྗེས་སེམས་ཅན་སྐྱོབ། །"],
            "src_annotated": ["སངས་རྒྱས་ལ་ཕྱག་འཚལ་ལོ། །", "གང་ཞིག་ཐུགས་རྗེས་སེམས་ཅན་སྐྱོབ། །"],
            "ctx_prev_src": [],
            "ctx_next_src": [],
            "ctx_prev_chunks": [],
            "outline_heading": "མཆོད་བརྗོད།",
            "source_footnotes": [],
            "work_metadata": {"title": "བསྟོད་པ།", "punctuation": "standard_shad"},
            "ref": ["Homage to the Buddha, who protects sentient beings through compassion."],
        },
    ]


def _install_mock_translators(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_complete(spec: str, system: str, user: str, **kwargs: Any) -> B.Completion:
        tag = kwargs.get("tag", "")
        if tag.startswith("v42-analyse:"):
            return B.Completion(text=json.dumps({"unit_type": "prose"}), spec=spec, input_tokens=100, output_tokens=50)
        if tag.startswith("v42-merge:"):
            return B.Completion(
                text=json.dumps(
                    {
                        "divergences": [],
                        "completeness_check": [{"clause_bo": "c1", "status": "ok", "note": ""}],
                        "self_review_findings": [],
                        "merged_english": "If all phenomena are empty, dependent origination would not hold.",
                        "footnotes": [],
                        "new_ledger_entries": [{"bo": "ཆོས", "en": "phenomena", "skt": "dharma", "note": ""}],
                    }
                ),
                spec=spec,
                input_tokens=200,
                output_tokens=80,
            )
        if tag.startswith("v42-reviewer:"):
            return B.Completion(text=json.dumps({"findings": []}), spec=spec, input_tokens=80, output_tokens=20)
        return B.Completion(
            text="If all phenomena are empty, dependent origination would be untenable.",
            spec=spec,
            input_tokens=120,
            output_tokens=25,
        )

    def fake_dm(text: str, **kwargs: Any) -> tuple[str, dict[str, Any]]:
        return (
            "If all dharmas are empty, dependent arising is untenable.",
            {"model": "dharmamitra:cat-translate", "status": "ok", "calls": 1, "calls_by_model": {"dharmamitra:cat-translate": 1}, "split_fallback": False},
        )

    monkeypatch.setattr(B, "complete", fake_complete)
    monkeypatch.setattr(DM, "translate_tibetan", fake_dm)


def test_t02_run_arms_eval_and_analyze_offline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _install_mock_translators(monkeypatch)
    items = _mock_items()
    arms = ["baseline@dm", "src10@opus", "v42@standard", "cn-frontier-direct", "cn-budget-direct"]

    # 1. Run generation (resumable atomic JSONL)
    gen_sum = T02_ARMS.run_benchmark_arms(
        "bo-hard-v1",
        arms,
        items,
        runs_dir=tmp_path,
        workers=1,
        cache_dir=tmp_path / "llm-cache",
        dm_cache_dir=tmp_path / "dm-cache",
    )
    for a in arms:
        assert gen_sum[a]["total"] == 2
        assert gen_sum[a]["errors"] == 0

    # Verify resume is a clean 0-new-item no-op
    gen_sum2 = T02_ARMS.run_benchmark_arms(
        "bo-hard-v1",
        ["cn-budget-direct"],
        items,
        runs_dir=tmp_path,
        workers=1,
        cache_dir=tmp_path / "llm-cache",
    )
    assert gen_sum2["cn-budget-direct"]["new"] == 0

    # 2. Mock multi-family evaluator (pointwise + 3-family pairwise)
    class _FakeComp:
        def __init__(self, text: str) -> None:
            self.text = text
            self.cached = False

    def fake_judge_complete(spec: str, system: str, user: str, sample: int = 0) -> _FakeComp:
        if "better" in user and "Translation 1" in user:
            # Slightly prefer whichever has "dependent origination" over "dependent arising"
            b = "2" if "dependent arising" in user.split("Translation 1")[1].split("Translation 2")[0] else "1"
            return _FakeComp(json.dumps({"better": b, "margin": "clear", "differences": []}))
        # strict-bdrc-v2 JSON
        return _FakeComp(
            json.dumps(
                {
                    "score_overall": 88.5,
                    "semantic_adequacy_score": 89,
                    "terminology_score": 88,
                    "doctrinal_precision_score": 89,
                    "calque_fluency_score": 88,
                    "script_hygiene_score": 90,
                    "style_register_score": 88,
                    "hard_errors": [],
                    "stylistic_notes": [],
                    "rationale": "Accurate and idiomatic Tibetan rendering.",
                }
            )
        )

    T02_EVAL.run_pointwise_eval(
        "bo-hard-v1",
        arms,
        ["strict-bdrc-v2"],
        ["opus", "gpt54"],
        items,
        runs_dir=tmp_path,
        workers=1,
        complete_fn=fake_judge_complete,
    )
    T02_EVAL.run_pairwise_arena(
        "bo-hard-v1",
        [("baseline@dm", "v42@standard"), ("baseline@dm", "cn-frontier-direct"), ("v42@standard", "cn-frontier-direct")],
        ["opus", "argon", "gpt54"],
        items,
        runs_dir=tmp_path,
        workers=1,
        complete_fn=fake_judge_complete,
    )
    ref_m = T02_EVAL.compute_ref_chrf("bo-hard-v1", arms, items, runs_dir=tmp_path)
    assert "v42@standard" in ref_m

    # 3. Aggregate & generate RESULTS.md
    summary = T02_ANALYZE.analyze_split("bo-hard-v1", runs_dir=tmp_path, boots=50)
    assert len(summary["arms"]) == 5
    assert "strict-bdrc-v2@opus" in summary["pointwise"]
    assert "strict-bdrc-v2@gpt54" in summary["pointwise"]
    assert summary["arena"] is not None
    assert set(summary["arena"]["per_family_elo"]) == {"claude", "gemini", "openai"}
    assert (tmp_path / "bo-hard-v1" / "RESULTS.md").exists()
    assert summary["generation"]["cn-budget-direct"]["avg_opus_calls"] == 0.0


def test_t02_v42_doc_showcase_offline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _install_mock_translators(monkeypatch)
    doc_json = tmp_path / "D1149.json"
    doc_json.write_text(
        json.dumps(
            {
                "name": "v42_showcase_D1149",
                "toh_id": "D1149",
                "lang": "bo",
                "stratum": "B09-stotra",
                "chunks": _mock_items(),
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    out = T02_DOC.run_doc_showcase(
        doc_json,
        out_dir=tmp_path / "out",
        max_chunks=2,
        cache_dir=tmp_path / "cache",
    )
    assert out["n_chunks"] == 2
    assert Path(out["docx_path"]).exists()
    assert Path(out["ledger_path"]).exists()
    assert Path(out["work_path"]).exists()
    assert Path(out["report_path"]).exists()
    assert out["verification"]["all_passed"] is True
    assert out["verification"]["passed_count"] == 17


def test_t02_summarize_all_offline(tmp_path: Path) -> None:
    import summarize_all as T02_SUM

    runs = tmp_path / "runs"
    hard = runs / "bo-hard-v1"
    hard.mkdir(parents=True)
    (hard / "summary.json").write_text(
        json.dumps(
            {
                "split": "bo-hard-v1",
                "arms": ["baseline@dm", "v42@standard", "cn-frontier-direct", "cn-budget-direct"],
                "generation": {
                    "baseline@dm": {"n": 60, "avg_calls": 1.0, "avg_opus_calls": 0.0, "avg_seconds": 5.0, "avg_words": 87.6, "avg_words_per_syl": 0.85, "cost_usd_nov2026": 0.0},
                    "v42@standard": {"n": 60, "avg_calls": 5.48, "avg_opus_calls": 4.48, "avg_seconds": 193.5, "avg_words": 88.0, "avg_words_per_syl": 0.85, "cost_usd_nov2026": 2.6744},
                    "cn-frontier-direct": {"n": 60, "avg_calls": 5.17, "avg_opus_calls": 3.17, "avg_seconds": 57.1, "avg_words": 80.6, "avg_words_per_syl": 0.774, "cost_usd_nov2026": 1.31},
                    "cn-budget-direct": {"n": 60, "avg_calls": 3.3, "avg_opus_calls": 0.0, "avg_seconds": 9.9, "avg_words": 89.3, "avg_words_per_syl": 0.874, "cost_usd_nov2026": 1.82},
                },
                "pointwise": {
                    "strict-bdrc-v2@opus": {
                        "baseline@dm": {"n": 60, "mean": 78.0, "ci_lo": 75.0, "ci_hi": 81.0, "major_errors": 20, "severe_lt80": 15, "zero_error_chunks": 5},
                        "v42@standard": {"n": 60, "mean": 89.5, "ci_lo": 88.0, "ci_hi": 91.0, "major_errors": 2, "severe_lt80": 1, "zero_error_chunks": 38},
                        "cn-frontier-direct": {"n": 60, "mean": 89.0, "ci_lo": 87.5, "ci_hi": 90.5, "major_errors": 3, "severe_lt80": 1, "zero_error_chunks": 35},
                        "cn-budget-direct": {"n": 60, "mean": 87.0, "ci_lo": 85.0, "ci_hi": 89.0, "major_errors": 5, "severe_lt80": 3, "zero_error_chunks": 25},
                    }
                },
                "strata": {
                    "strict-bdrc-v2@opus": {
                        "H3-variants-apparatus": {"baseline@dm": 74.0, "v42@standard": 90.0, "cn-frontier-direct": 88.0, "cn-budget-direct": 86.0}
                    }
                },
                "arena": {
                    "pooled_elo": {"ratings": {"v42@standard": 1620.0, "cn-frontier-direct": 1590.0, "cn-budget-direct": 1510.0, "baseline@dm": 1280.0}},
                    "per_family_elo": {"claude": {"ratings": {"v42@standard": 1630.0}}, "gemini": {"ratings": {"v42@standard": 1610.0}}, "openai": {"ratings": {"v42@standard": 1620.0}}},
                    "pairwise_cross_family": {"claude__vs__openai": {"elo_pearson_r": 0.95, "elo_spearman_rho": 0.94, "concordance": 0.88}},
                },
                "pair_details": {
                    "gpt54:cn-frontier-direct__vs__v42@standard": {
                        "judge": "gpt54",
                        "sys_a": "cn-frontier-direct",
                        "sys_b": "v42@standard",
                        "wins_a": 20,
                        "wins_b": 30,
                        "ties": 10,
                        "win_rate_b_decided": 0.6,
                        "order_consistency": 0.88,
                        "length_control": {"beta0": 0.35, "p_beta0": 0.08, "longer_win_pct": 0.51},
                    }
                },
                "ref_metrics": {},
            }
        ),
        encoding="utf-8",
    )
    out = T02_SUM.build_cross_split_summary(runs_dir=runs, t01_dir=tmp_path / "t01", output_dir=tmp_path / "out")
    assert out["splits_present"] == ["bo-hard-v1"]
    md = (tmp_path / "out" / "RESULTS.md").read_text(encoding="utf-8")
    assert "## 1. Cross-Split Master Results" in md
    assert "H3-variants-apparatus" in md
    assert "Chinese E23/E24" in md

