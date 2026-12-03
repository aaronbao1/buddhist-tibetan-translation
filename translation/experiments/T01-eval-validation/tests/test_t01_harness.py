"""Offline end-to-end unit tests for T01-eval-validation (T-EvalVal). Zero live API calls."""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

import pytest

T01 = Path(__file__).resolve().parents[1]
if str(T01) not in sys.path:
    sys.path.insert(0, str(T01))

import _common  # noqa: E402
import analyze  # noqa: E402
import build_traps  # noqa: E402
import run_val_a  # noqa: E402
import run_val_b  # noqa: E402
import run_val_c  # noqa: E402
from mitra_eval.backends import Completion  # noqa: E402
from mitra_eval.unsaturate import split_atomic_clauses  # noqa: E402

SAMPLE_ITEMS = [
    {
        "id": f"bo_ev:D40{k}:b0",
        "lang": "bo",
        "work": f"D40{k}",
        "group": f"D40{k}",
        "split": "dev" if k < 4 else "val",
        "stratum": "84000",
        "src": [
            "དེའི་ཚེ་བཅོམ་ལྡན་འདས་ཀྱིས་བྱང་ཆུབ་སེམས་དཔའ་རྣམས་ལ་བཀའ་སྩལ་པ།",
            "རྣམ་ཤེས་དང་ཡེ་ཤེས་ཀྱི་ཁྱད་པར་ཀུན་རྫོབ་དང་དོན་དམ་གྱི་བདེན་པ་གཉིས་ལས་རྟོགས་པར་བྱའོ།",
            "སྟོང་པ་ཉིད་དང་སྙིང་རྗེ་ཟུང་དུ་འཇུག་པ་བསྒོམ་པར་བྱ་སྟེ། འགྲོ་བ་ཐམས་ཅད་སངས་རྒྱས་པར་གྱུར་ཅིག །",
        ],
        "ref": [
            "At that time, the Blessed One spoke to the bodhisattvas.",
            "The distinction between consciousness and primordial wisdom is understood through the two truths of conventional and ultimate reality.",
            "Cultivate the union of emptiness and compassion so that all beings may attain buddhahood.",
        ],
        "ctx_prev_src": ["སྔོན་གྱི་སངས་རྒྱས་རྣམས་ལ་ཕྱག་འཚལ་ལོ།"],
    }
    for k in range(1, 7)
]


def _fake_complete(fn):
    def complete(spec, system, user, *, sample=0, **kw):
        payload = fn(spec, system, user, sample)
        text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        return Completion(text=text, spec=spec, seconds=0.01, input_tokens=80, output_tokens=40, cached=False)
    return complete


# ------------------------------------------------------------------------------------------- _common & leakage guard


def test_load_bo_items_and_held_out_leakage_guard(tmp_path: Path):
    p = tmp_path / "bo-eval-val-v1.json"
    p.write_text(json.dumps({"items": SAMPLE_ITEMS}, ensure_ascii=False), encoding="utf-8")
    items = _common.load_bo_items(p)
    assert len(items) == 6
    assert all(it["lang"] == "bo" and it["tib_syllables"] > 20 and not it["flag_length"] for it in items)

    # Injecting a held-out test item MUST raise ValueError
    bad = [*SAMPLE_ITEMS, {**SAMPLE_ITEMS[0], "id": "bo:leak:1", "split": "test"}]
    p_bad = tmp_path / "bad.json"
    p_bad.write_text(json.dumps({"items": bad}, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="Held-out split leakage"):
        _common.load_bo_items(p_bad)


def test_config_quotas_sum_to_54():
    cfg = _common.load_config()
    total = sum(v["count"] for v in cfg["val_b_trap_quotas"].values())
    assert total == 54
    assert len(cfg["val_b_trap_quotas"]) == 9


# ------------------------------------------------------------------------------------------- build_traps (Val B + Val A)


def test_validate_trap_edit_deterministic_rules():
    it = _common.normalize_item(SAMPLE_ITEMS[0])
    base = it["ref"]
    good = {
        "found": True,
        "term_bo": "རྣམ་ཤེས",
        "original_span": "consciousness",
        "corrupted_span": "ordinary awareness",
        "edited": base.replace("consciousness", "ordinary awareness"),
        "why": "false friend swap",
    }
    assert build_traps.validate_trap_edit("TERM_DOCT_FF", it, base, good) is None
    assert build_traps.validate_trap_edit("TERM_DOCT_FF", it, base, {"found": False}) == "not_found"
    assert build_traps.validate_trap_edit("TERM_DOCT_FF", it, base, {**good, "edited": base}) == "unchanged"
    assert build_traps.validate_trap_edit("TERM_DOCT_FF", it, base, {**good, "edited": base + " རྣམ་ཤེས"}) == "stray_tibetan_script"
    assert build_traps.validate_trap_edit("OM_CLAUSE_FORMULA", it, base, {**good, "edited": base + " extra"}) == "omission_did_not_shorten"
    assert build_traps.validate_trap_edit("ADD_GLOSS", it, base, {**good, "corrupted_span": "short", "edited": base + " short"}) == "addition_too_short"


def test_build_val_b_traps_end_to_end_and_run_val_b(tmp_path: Path):
    items_path = tmp_path / "bo-eval-val-v1.json"
    items_path.write_text(json.dumps({"items": SAMPLE_ITEMS}, ensure_ascii=False), encoding="utf-8")
    items = _common.load_bo_items(items_path)
    base_map = {it["id"]: it["ref"] for it in items}

    # Build a synthetic Tibetan SQLite lexicon for armed J2 testing
    lex_dir = tmp_path / "lexicon_bo"
    lex_dir.mkdir()
    conn = sqlite3.connect(lex_dir / "lexicon.sqlite")
    conn.execute("CREATE TABLE entries (headword TEXT, sanskrit TEXT, gloss TEXT)")
    conn.execute("INSERT INTO entries VALUES (?, ?, ?)", ("རྣམ་ཤེས", "vijñāna", "consciousness"))
    conn.execute("INSERT INTO entries VALUES (?, ?, ?)", ("སྟོང་པ་ཉིད", "śūnyatā", "emptiness"))
    conn.commit()
    conn.close()

    def editor_and_verifier(spec, system, user, sample):
        if "constructing single-defect minimal-pair" in system:
            base = user.split('Faithful English translation:\n"""\n')[1].split('\n"""')[0]
            return {
                "found": True,
                "term_bo": "རྣམ་ཤེས",
                "original_span": "consciousness",
                "corrupted_span": "mere mood",
                "edited": base.replace("consciousness", "mere mood"),
                "why": "Replaced technical vijñāna with ordinary sense 'mere mood'.",
            }
        if "verifying whether a proposed minimal-pair" in system:
            c1 = user.split('Candidate 1:\n"""\n')[1].split('\n"""')[0]
            return {"more_faithful": 1 if "consciousness" in c1 else 2, "genuine_defect": True, "confidence": 5, "note": "clear"}
        # Paraphrase editor from bench.build
        base = user.split('Translation to edit:\n"""\n')[1].split('\n"""')[0]
        para = base.replace("At that time, the Blessed One spoke to", "On that occasion, the Blessed One addressed")
        return {"edited": para, "before": "At that time", "after": "On that occasion", "what_changed": "light paraphrase"}

    quotas = {
        "TERM_DOCT_FF": {"v42_code": "DOCT", "count": 2, "severity": "major"},
        "GRAM_NEGATION": {"v42_code": "GRAM", "count": 1, "severity": "critical"},
    }
    built = build_traps.build_val_b_traps(
        items, base_map, quotas, tmp_path / "data",
        editor="openai:gpt-5.4",
        verifiers=["claude-cli:sonnet", "gemini:gemini-4-argon@medium"],
        complete=_fake_complete(editor_and_verifier),
        jobs=2,
    )
    assert built["total_valid_traps"] == 3
    assert built["paraphrases"] >= 2

    # Run Val B pointwise (strict-bdrc-v2 + armed evidence-armed-judge) and pairwise (pair-choice-noref)
    cases = run_val_b.load_val_b_cases(items_path, tmp_path / "data/traps-bo-54.json", tmp_path / "data/paraphrases-bo-54.json")
    assert len(cases) == 3

    def judge_responder(spec, system, user, sample):
        if "Translation 1:" in user:
            t1 = user.split('Translation 1:\n"""\n')[1].split('\n"""')[0]
            t2 = user.split('Translation 2:\n"""\n')[1].split('\n"""')[0]
            if ("mere mood" in t2) and ("mere mood" not in t1):
                return {"differences": [{"translation_1": "consciousness", "translation_2": "mere mood", "matches_source": "1"}], "better": "1", "margin": "decisive"}
            if ("mere mood" in t1) and ("mere mood" not in t2):
                return {"differences": [{"translation_1": "mere mood", "translation_2": "consciousness", "matches_source": "2"}], "better": "2", "margin": "decisive"}
            return {"differences": [], "better": "tie", "margin": "none"}

        is_trap = "mere mood" in user
        if "hard_errors" in user:
            return {
                "hard_errors": [{"category": "terminology", "severity": "major", "span": "mere mood", "explanation": "wrong sense of རྣམ་ཤེས"}] if is_trap else [],
                "stylistic_notes": [],
                "semantic_adequacy_score": 70 if is_trap else 96,
                "terminology_score": 55 if is_trap else 96,
                "doctrinal_precision_score": 60 if is_trap else 96,
                "calque_fluency_score": 92, "script_hygiene_score": 98, "style_register_score": 95,
                "score_overall": 68 if is_trap else 96,
                "rationale": "Trap detected." if is_trap else "Clean.",
            }
        # evidence-armed-judge
        n_cl = len(split_atomic_clauses(SAMPLE_ITEMS[0]["src"]))
        return {
            "term_audit": [{"term": "རྣམ་ཤེས", "rendered_as": "mere mood" if is_trap else "consciousness",
                            "status": "ordinary_sense_swap" if is_trap else "faithful", "note": "vijñāna"}],
            "clauses": [{"n": i, "verdict": "major_error" if (is_trap and i == 2) else "exact",
                         "defect_type": "doctrinal_term" if (is_trap and i == 2) else "none", "note": ""} for i in range(1, n_cl + 1)],
            "calque_tax": 0, "script_hygiene": 0, "order_ok": True, "extra_additions": [],
            "holistic": 66 if is_trap else 96,
        }

    fake_j = _fake_complete(judge_responder)
    out_b = tmp_path / "runs/val-b"
    for spec in ("claude-cli:claude-opus-5-5", "openai:gpt-5.4"):
        run_val_b.run_val_b_pointwise("strict-bdrc-v2", spec, cases, out_b, jobs=2, complete=fake_j)
        run_val_b.run_val_b_pointwise("evidence-armed-judge", spec, cases, out_b, lexicon_dir=lex_dir, jobs=2, complete=fake_j)
        run_val_b.run_val_b_pairwise("pair-choice-noref", spec, cases, out_b, jobs=2, complete=fake_j)

    summ_b = run_val_b.summarize_val_b(cases, out_b, boots=40)
    assert summ_b["pair-choice-noref@claude-cli_claude-opus-5-5"]["trap_recall"] == 1.0
    assert summ_b["strict-bdrc-v2@claude-cli_claude-opus-5-5"]["trap_recall"] == 1.0
    assert summ_b["evidence-armed-judge@openai_gpt-5.4"]["trap_recall"] == 1.0
    assert summ_b["strict-bdrc-v2@claude-cli_claude-opus-5-5"]["paraphrase_net"] == 0.0


# ------------------------------------------------------------------------------------------- Val C & analyze.py gates


def test_run_val_c_three_family_and_analyze_gates(tmp_path: Path):
    items_path = tmp_path / "bo-eval-val-v1.json"
    items_path.write_text(json.dumps({"items": SAMPLE_ITEMS}, ensure_ascii=False), encoding="utf-8")
    items = _common.load_bo_items(items_path)

    arms = ["baseline@dm", "baseline@opus", "baseline@argon"]
    fams = {"baseline@dm": "other", "baseline@opus": "claude", "baseline@argon": "gemini"}
    trans = {
        "baseline@dm": {it["id"]: "Basic rough rendering of the Tibetan passage." for it in items},
        "baseline@argon": {it["id"]: it["ref"] + " " for it in items},
        "baseline@opus": {it["id"]: it["ref"].replace("buddhahood", "awakening") for it in items},
    }

    def rank_of(txt: str) -> int:
        if "Basic rough" in txt:
            return 1
        if "awakening" in txt:
            return 3
        return 2

    def val_c_judge(spec, system, user, sample):
        if "Translation 1:" in user:
            t1 = user.split('Translation 1:\n"""\n')[1].split('\n"""')[0]
            t2 = user.split('Translation 2:\n"""\n')[1].split('\n"""')[0]
            r1, r2 = rank_of(t1), rank_of(t2)
            b = "1" if r1 > r2 else ("2" if r2 > r1 else "tie")
            return {"differences": [], "better": b, "margin": "decisive" if abs(r1 - r2) >= 2 else ("clear" if b != "tie" else "none")}
        hyp = user.split('Candidate English translation:\n"""\n')[1].split('\n"""')[0]
        rk = rank_of(hyp)
        sc = {1: 72, 2: 86, 3: 92}[rk]
        return {
            "hard_errors": [], "stylistic_notes": [],
            "semantic_adequacy_score": sc, "terminology_score": sc, "doctrinal_precision_score": sc,
            "calque_fluency_score": sc, "script_hygiene_score": 96, "style_register_score": sc,
            "score_overall": sc, "rationale": "ok",
        }

    fake_j = _fake_complete(val_c_judge)
    out_c = tmp_path / "runs/val-c"
    for spec in ("claude-cli:claude-opus-5-5", "gemini:gemini-4-argon@medium", "openai:gpt-5.4"):
        run_val_c.run_val_c_pointwise(items, trans, arms, "strict-bdrc-v2", spec, out_c, jobs=2, complete=fake_j)
        run_val_c.run_val_c_arena(items, trans, arms, "pair-choice-noref", spec, out_c, jobs=2, complete=fake_j)

    summ_c = run_val_c.summarize_val_c(items, arms, fams, out_c, anchor_family="openai", boots=40)
    ar = summ_c["arena"]["pair-choice-noref:binary"]
    assert ar["families"] == ["claude", "gemini", "openai"]
    assert ar["pooled_elo"]["spread"] > 150.0
    assert ar["self_preference_dual"]["spi_pp"] == 0.0
    assert ar["anchor_bias"]["anchor"] == "openai"

    # Evaluate Go/No-Go gates with analyze.py
    cfg = _common.load_config()
    report = analyze.evaluate_gates(cfg, None, None, summ_c)
    assert any(c["gate"] == "G3" and c["status"] == "PASS" for c in report["checks"])
    assert any(c["gate"] == "G4" and c["status"] == "PASS" for c in report["checks"])
    assert any(c["gate"] == "G5" and c["status"] == "PASS" for c in report["checks"])
    md = analyze.render_markdown(report, None, None, summ_c)
    assert "T01 — Tibetan Judge Validation" in md and "baseline@opus" in md
