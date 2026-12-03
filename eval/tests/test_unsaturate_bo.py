"""Offline unit tests for Classical Tibetan (bo) support & multi-family judging across mitra_eval (B1-B6)."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from mitra_eval import backends, methods
from mitra_eval.backends import Completion
from mitra_eval.bench import build
from mitra_eval.unsaturate import (
    analyze_multi_family_arena,
    atomic_clause_mqm,
    build_evidence_pack,
    evidence_armed_judge,
    map_to_v42_mqm,
    pair_choice_noref,
    split_atomic_clauses,
    strict_bdrc_v2,
    tibetan_syllables,
)

SAMPLE_BO_ITEM = {
    "id": "bo:D4017:b0",
    "lang": "bo",
    "work": "D4017",
    "src": (
        "༄༅། །དེའི་ཚེ་བཅོམ་ལྡན་འདས་ཀྱིས་བྱང་ཆུབ་སེམས་དཔའ་རྣམས་ལ་བཀའ་སྩལ་པ། "
        "རིགས་ཀྱི་བུ་དག་ཁྱེད་ཀྱིས་འགྲོ་བ་ཐམས་ཅད་ལ་ཕན་པ་དང་བདེ་བའི་ཕྱིར། "
        "སྒོ་དྲུག་པ་ཞེས་བྱ་བའི་གཟུངས་ཟུང་ཤིག །དེ་ནི་འདི་ལྟ་སྟེ།\n"
        "རྣམ་ཤེས་དང་ཡེ་ཤེས་ཀྱི་ཁྱད་པར་ཀུན་རྫོབ་དང་དོན་དམ་གྱི་བདེན་པ་གཉིས་ལས་རྟོགས་པར་བྱའོ༎"
    ),
    "ref": "SHOULD NEVER BE READ BY REFERENCE-FREE JUDGES",
}

FORBIDDEN_ZH_LEAKS = ("Chinese", "Soothill", "Taisho", "Siddham", "stray CJK", "term_zh")


def _fake_complete(payload_or_fn):
    calls: list[dict] = []

    def complete(spec, system, user, *, sample=0, **kw):
        calls.append({"spec": spec, "system": system, "user": user, "sample": sample})
        payload = payload_or_fn(spec, system, user, sample) if callable(payload_or_fn) else payload_or_fn
        text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
        return Completion(text=text, spec=spec, seconds=0.01, input_tokens=100, output_tokens=50, cached=False)

    complete.calls = calls  # type: ignore[attr-defined]
    return complete


# ------------------------------------------------------------------------------------------- B1: Tibetan clause splitting


def test_b1_tibetan_syllables_and_shad_clause_splitting():
    src = SAMPLE_BO_ITEM["src"]
    syls = tibetan_syllables(src)
    assert len(syls) > 40
    assert all("།" not in s and "་" not in s for s in syls)

    clauses = split_atomic_clauses(src)
    assert clauses == split_atomic_clauses(src)  # deterministic
    assert 4 <= len(clauses) <= 16
    # Opening yig mgo ༄༅། ། must be merged into clause 1, not left as a standalone tiny clause
    assert clauses[0].startswith("༄༅།")
    assert len(tibetan_syllables(clauses[0])) >= 10
    # Orphan shad after ག (ཟུང་ཤིག །) must not create a separate 0-syllable clause
    assert all(len(tibetan_syllables(c)) >= 4 for c in clauses)


def test_b1_tibetan_verse_gter_shad_and_max_clauses_cap():
    verse = "\n".join(f"སྟོང་པ་ཉིད་དང་སྙིང་རྗེ་ཟུང་དུ་འཇུག་པ་ཡི{i}།" for i in range(25))
    capped = split_atomic_clauses(verse, max_clauses=12)
    assert 2 <= len(capped) <= 12

    gter = (
        "ཨེ་མ་ཧོ༔ ངོ་མཚར་རྨད་དུ་བྱུང་བའི་ཆོས་ཉིད་ཀྱི་དབྱིངས༔ "
        "ཀུན་བཟང་ཡེ་ཤེས་ཀྱི་རོལ་པ་མ་འགགས་པར་འཆར་བ༔ "
        "འགྲོ་བ་ཐམས་ཅད་བྱང་ཆུབ་མཆོག་ཏུ་གྱུར་ཅིག༔"
    )
    gter_clauses = split_atomic_clauses(gter)
    assert len(gter_clauses) >= 3


def test_b1_unpunctuated_long_tibetan_connective_fallback():
    # 45+ syllables with no shad at all (Old Tibetan / Dunhuang style), including གནས་, བདེ་, དེ་བཞིན་གཤེགས་པ་
    unpunct = (
        "བཅོམ་ལྡན་འདས་དེ་བཞིན་གཤེགས་པས་བྱང་ཆུབ་སེམས་དཔའ་རྣམས་ལ་བདེ་བའི་གནས་བསྟན་ནས་ "
        "ཐམས་ཅད་རྗེས་སུ་ཡི་རང་སྟེ་ "
        "བསྟན་པ་དེ་ལ་གུས་པས་ཕྱག་འཚལ་ཞིང་ "
        "སེམས་ཅན་ཐམས་ཅད་ཀྱི་དོན་དུ་སྨོན་ལམ་བཏབ་ནས་ "
        "རང་རང་གི་གནས་སུ་སོང་ངོ་"
    )
    clauses = split_atomic_clauses(unpunct)
    assert len(clauses) >= 3
    # Must NOT split inside གནས་, བདེ་བ་, or དེ་བཞིན་གཤེགས་པ་
    assert any("དེ་བཞིན་གཤེགས་པས" in c for c in clauses)
    assert any("བདེ་བའི་གནས་" in c for c in clauses)


def test_b1_inline_variants_never_split_across_shad_and_adjacent_vars_extracted():
    # Shad inside ༼ ... ༽ must stay balanced inside one clause
    src = (
        "དེའི་ཚེ་བཅོམ་ལྡན་འདས་ཀྱིས་༼སངས་རྒྱས་བཅོམ་ལྡན་འདས་ཀྱིས། བྱང་ཆུབ་སེམས་དཔའ་རྣམས་ལ་༽"
        "ཆོས་ཀྱི་འཁོར་ལོ་བསྐོར་ཏེ། འགྲོ་བ་ཐམས་ཅད་བདེ་བ་ལ་བཀོད་དོ།"
    )
    clauses = split_atomic_clauses(src)
    assert all(c.count("༼") == c.count("༽") for c in clauses)

    # Adjacent no-space inline variants must yield 2 separate variants, not 1 greedy swallow
    ev = build_evidence_pack({"id": "bo:v", "lang": "bo", "src": "རྔོས་༼དངོས༽བསྒོམ་༼སྒོམ༽།"}, resources_dir=Path("/nonexistent"))
    assert ev["n_variants"] == 2
    assert "རྔོས་ ༼ དངོས ༽" in ev["block"]
    assert "བསྒོམ་ ༼ སྒོམ ༽" in ev["block"]


def test_b4_missing_lang_key_infers_tibetan_without_leak_or_keyerror():
    no_lang_item = {"id": "bo:nolang", "src": SAMPLE_BO_ITEM["src"]}
    fake_pw = _fake_complete({"differences": [], "better": "1", "margin": "slight"})
    v = pair_choice_noref(no_lang_item, "Trans 1", "Trans 2", "fake:m", complete=fake_pw)
    assert (v["score_1"], v["score_2"]) == (65.0, 35.0)
    assert "Classical Tibetan" in fake_pw.calls[0]["system"]
    assert "Classical Tibetan" in fake_pw.calls[0]["user"]
    for tok in FORBIDDEN_ZH_LEAKS:
        assert tok not in fake_pw.calls[0]["system"]
        assert tok not in fake_pw.calls[0]["user"]


# ------------------------------------------------------------------------------------------- B2: bench/build.py script check


@pytest.mark.parametrize("cls,edited,lang,ok", [
    ("untranslated", "The Blessed One spoke. རྣམ་ཤེས་དང་ཡེ་ཤེས།", "bo", True),
    ("untranslated", "The Blessed One spoke clearly to everyone.", "bo", False),
    ("term_swap", "The Blessed One taught སྟོང་པ་ཉིད to the monks.", "bo", False),
    ("negation", "The Blessed One did not speak to the bodhisattvas.", "bo", True),
    ("untranslated", "The Blessed One spoke. 阿難聞之。", "zh", True),
    ("untranslated", "The Blessed One spoke. རྣམ་ཤེས།", "zh", False),  # Tibetan script fails zh untranslated check
])
def test_b2_check_edit_script_aware(cls, edited, lang, ok):
    base = "The Blessed One spoke to the bodhisattvas."
    assert (build.check_edit(cls, base, edited, lang=lang) is None) == ok


# ------------------------------------------------------------------------------------------- B3: backends.py (OpenAI, Gemini @level, .env)


def test_b3_openai_backend_payload_and_reasoning_effort(monkeypatch):
    seen = []

    def fake_post(url, body, headers, timeout):
        seen.append((url, body, headers))
        return {
            "choices": [{"message": {"content": '{"score": 91}'}}],
            "usage": {
                "prompt_tokens": 120,
                "completion_tokens": 80,
                "completion_tokens_details": {"reasoning_tokens": 30},
            },
        }

    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.delenv("MEVAL_OPENAI_REASONING", raising=False)
    monkeypatch.setattr(backends, "_post", fake_post)

    # Bare gpt-5.4: no temperature, max_completion_tokens=4096
    c1 = backends.complete("openai:gpt-5.4", "sys", "usr", cache_dir=None)
    assert c1.text == '{"score": 91}'
    assert c1.input_tokens == 120 and c1.output_tokens == 80
    assert c1.meta["reasoning_tokens"] == 30
    assert seen[0][0].endswith("/chat/completions")
    assert seen[0][1]["model"] == "gpt-5.4"
    assert "temperature" not in seen[0][1]
    assert seen[0][1]["max_completion_tokens"] == 4096

    # gpt-5.4@medium: reasoning_effort="medium", max_completion_tokens=8192
    backends.complete("openai:gpt-5.4@medium", "sys", "usr", cache_dir=None)
    assert seen[1][1]["model"] == "gpt-5.4"
    assert seen[1][1]["reasoning_effort"] == "medium"
    assert seen[1][1]["max_completion_tokens"] == 8192
    assert "temperature" not in seen[1][1]

    # gpt-5.4@none: temperature=0 allowed
    backends.complete("openai:gpt-5.4@none", "sys", "usr", cache_dir=None)
    assert seen[2][1]["reasoning_effort"] == "none"
    assert seen[2][1]["temperature"] == 0


def test_b3_gemini_thinking_level_and_thought_filtering(monkeypatch):
    seen = []

    def fake_post(url, body, headers, timeout):
        seen.append((url, body))
        return {
            "candidates": [{
                "content": {
                    "parts": [
                        {"thought": True, "text": '{"not": "the answer"}'},
                        {"text": '{"score": 88}'},
                    ]
                }
            }],
            "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 20, "thoughtsTokenCount": 100},
        }

    monkeypatch.setenv("GEMINI_API_KEY", "test-gem")
    monkeypatch.setattr(backends, "_post", fake_post)

    # gemini-4-argon@medium -> thinkingLevel=MEDIUM, maxOutputTokens=8192, thought part skipped
    c = backends.complete("gemini:gemini-4-argon@medium", "sys", "usr", cache_dir=None)
    assert c.text == '{"score": 88}'
    assert c.output_tokens == 120
    assert c.meta["thoughts_tokens"] == 100
    assert "/models/gemini-4-argon:generateContent" in seen[0][0]
    assert seen[0][1]["generationConfig"] == {
        "maxOutputTokens": 8192,
        "thinkingConfig": {"thinkingLevel": "MEDIUM"},
    }

    # Bare gemini-3.8-flash -> preserves legacy thinkingBudget=0 & temperature=0
    backends.complete("gemini:gemini-3.8-flash", "sys", "usr", cache_dir=None)
    assert seen[1][1]["generationConfig"]["temperature"] == 0
    assert seen[1][1]["generationConfig"]["thinkingConfig"] == {"thinkingBudget": 0}


def test_b3_dotenv_autoload_and_opt_out(tmp_path: Path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("# comment\nGEMINI_API_KEY='from-dotenv-key'\n", encoding="utf-8")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("MEVAL_NO_DOTENV", raising=False)
    monkeypatch.setattr(backends, "_DOTENV_CACHE", None)
    monkeypatch.setattr(backends, "_dotenv_candidates", lambda: (env_file,))

    assert backends._get_env("GEMINI_API_KEY") == "from-dotenv-key"
    monkeypatch.setenv("MEVAL_NO_DOTENV", "1")
    assert backends._get_env("GEMINI_API_KEY") == ""


# ------------------------------------------------------------------------------------------- B4: Clean Tibetan prompts & term_bo parsing


def test_b4_all_four_methods_zero_chinese_leakage_on_tibetan():
    clauses = split_atomic_clauses(SAMPLE_BO_ITEM["src"])
    n = len(clauses)

    # J1 atomic-clause-mqm
    fake_j1 = _fake_complete({
        "clauses": [{"n": i, "verdict": "exact", "defect_type": "none", "note": ""} for i in range(1, n + 1)],
        "calque_tax": 0, "script_hygiene": 0, "order_ok": True, "extra_additions": [], "holistic": 96,
    })
    v1 = atomic_clause_mqm(SAMPLE_BO_ITEM, "At that time, the Blessed One addressed the bodhisattvas.", "fake:m", complete=fake_j1)
    assert v1["n_clauses"] == n and n >= 4
    for tok in FORBIDDEN_ZH_LEAKS:
        assert tok not in fake_j1.calls[0]["user"]
        assert tok not in fake_j1.calls[0]["system"]
    assert "Classical Tibetan" in fake_j1.calls[0]["user"]
    assert "SHOULD NEVER BE READ" not in fake_j1.calls[0]["user"]

    # J2 evidence-armed-judge (graceful no-lexicon fallback + term_bo parsing)
    fake_j2 = _fake_complete({
        "term_audit": [
            {"term": "རྣམ་ཤེས", "rendered_as": "primordial wisdom", "status": "ordinary_sense_swap",
             "note": "confused vijñāna with jñāna (ཡེ་ཤེས)"}
        ],
        "clauses": [{"n": i, "verdict": "exact", "defect_type": "none", "note": ""} for i in range(1, n + 1)],
        "calque_tax": 0, "script_hygiene": 0, "order_ok": True, "extra_additions": [], "holistic": 94,
    })
    v2 = evidence_armed_judge(SAMPLE_BO_ITEM, "At that time... primordial wisdom...", "fake:m",
                              complete=fake_j2, resources_dir=Path("/nonexistent/bo/dir"))
    for tok in FORBIDDEN_ZH_LEAKS:
        assert tok not in fake_j2.calls[0]["user"]
    assert "No external Tibetan dictionary block was attached" in fake_j2.calls[0]["user"]
    # Enforced term_audit penalty works on Tibetan term key
    assert v2["term_audit"][0]["term"] == "རྣམ་ཤེས"
    assert v2["score"] < 85.0
    assert any("རྣམ་ཤེས" in e["explanation"] for e in v2["errors"])

    # J4 strict-bdrc-v2
    fake_j4 = _fake_complete({
        "hard_errors": [], "stylistic_notes": [],
        "semantic_adequacy_score": 96, "terminology_score": 95, "doctrinal_precision_score": 96,
        "calque_fluency_score": 94, "script_hygiene_score": 98, "style_register_score": 95,
        "score_overall": 96, "rationale": "Accurate Classical Tibetan rendering.",
    })
    v4 = strict_bdrc_v2(SAMPLE_BO_ITEM, "At that time, the Blessed One spoke.", "fake:m", complete=fake_j4)
    assert v4["score"] == 96.0
    for tok in FORBIDDEN_ZH_LEAKS:
        assert tok not in fake_j4.calls[0]["user"]
    assert "ergative" in fake_j4.calls[0]["user"]

    # J3 pair-choice-noref
    fake_j3 = _fake_complete({"differences": [], "better": "1", "margin": "clear"})
    v3 = pair_choice_noref(SAMPLE_BO_ITEM, "Translation A", "Translation B", "fake:m", complete=fake_j3)
    assert (v3["score_1"], v3["score_2"]) == (80.0, 20.0)
    for tok in FORBIDDEN_ZH_LEAKS:
        assert tok not in fake_j3.calls[0]["user"]
    assert "Classical Tibetan" in fake_j3.calls[0]["user"]


# ------------------------------------------------------------------------------------------- B5: Tibetan build_evidence_pack


def test_b5_tibetan_evidence_pack_json_variants_and_ledger(tmp_path: Path):
    (tmp_path / "glossary-bo.json").write_text(
        json.dumps({
            "རྣམ་ཤེས": "Skt. vijñāna, consciousness",
            "ཡེ་ཤེས": "Skt. jñāna, primordial wisdom / gnosis",
            "ཀུན་རྫོབ": "Skt. saṃvṛti, conventional / relative",
            "དང": "and (stopword)",
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    item = {
        **SAMPLE_BO_ITEM,
        "src": SAMPLE_BO_ITEM["src"] + "\nརྔོས་ ༼ དངོས ༽ མཆོད་པའི་མཆོག་(གྱི་,གྱ་)ནོམ་པ།",
        "source_footnotes": [{"id": "fn1", "text": "P: བསྒོམ། N: སྒོམ།", "kind": "variant"}],
        "ledger": [{"bo": "བཅོམ་ལྡན་འདས", "en": "the Blessed One"}],
        "commentary": "འདི་ནི་དབུ་མའི་དགོངས་པའོ།",
    }
    ev = build_evidence_pack(item, resources_dir=tmp_path)
    assert ev["n_glossary"] == 3  # stopword དང excluded
    assert ev["n_false_friends"] == 3
    assert ev["n_variants"] == 3  # inline ༼ ༽ + Esukhia (a,b) + source_footnote
    assert ev["has_commentary"] is True
    assert "<tibetan_dictionary" in ev["block"]
    assert "<tibetan_apparatus" in ev["block"]
    assert "<term_ledger>" in ev["block"]
    assert "soothill" not in ev["block"].lower()
    assert "taisho" not in ev["block"].lower()
    assert "SHOULD NEVER BE READ" not in ev["block"]


def test_b5_tibetan_evidence_pack_sqlite(tmp_path: Path):
    db = tmp_path / "lexicon.sqlite"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE entries (headword TEXT, sanskrit TEXT, gloss TEXT)")
    conn.execute("INSERT INTO entries VALUES (?, ?, ?)", ("རྣམ་ཤེས", "vijñāna", "consciousness"))
    conn.execute("INSERT INTO entries VALUES (?, ?, ?)", ("དོན་དམ་", "paramārtha", "ultimate reality"))
    conn.commit()
    conn.close()

    ev = build_evidence_pack(SAMPLE_BO_ITEM, resources_dir=tmp_path)
    assert ev["n_glossary"] == 2
    assert "རྣམ་ཤེས" in ev["glossary_terms"] and "དོན་དམ" in ev["glossary_terms"]
    assert "vijñāna" in ev["block"] and "paramārtha" in ev["block"]


# ------------------------------------------------------------------------------------------- B6: 3-family arena & v4.2 MQM mapping


def test_b6_multi_family_arena_with_external_anchor():
    systems = ["sys_c", "sys_g", "sys_dm"]
    fams = {"sys_c": "claude", "sys_g": "gemini", "sys_dm": "other"}

    def _raw(item_id, sa, sb, winner, len_a=100, len_b=100):
        s_a, s_b = (80.0, 20.0) if winner == "a" else ((20.0, 80.0) if winner == "b" else (50.0, 50.0))
        return [
            {"item": item_id, "sys_a": sa, "sys_b": sb, "first": "a", "score_a": s_a, "score_b": s_b, "len_a": len_a, "len_b": len_b},
            {"item": item_id, "sys_a": sa, "sys_b": sb, "first": "b", "score_a": s_a, "score_b": s_b, "len_a": len_a, "len_b": len_b},
        ]

    raw_c, raw_g, raw_o = [], [], []
    for k in range(20):
        iid = f"bo_{k}"
        # All 3 judges agree sys_c > sys_dm and sys_g > sys_dm
        for bucket in (raw_c, raw_g, raw_o):
            bucket += _raw(iid, "sys_dm", "sys_c", "b", 100, 98)
            bucket += _raw(iid, "sys_dm", "sys_g", "b", 100, 102)
        # On sys_c vs sys_g: neutral OpenAI anchor splits 10/10, Claude favors sys_c 16/20, Gemini favors sys_g 14/20
        raw_o += _raw(iid, "sys_c", "sys_g", "a" if k < 10 else "b", 98, 102)
        raw_c += _raw(iid, "sys_c", "sys_g", "a" if k < 16 else "b", 98, 102)
        raw_g += _raw(iid, "sys_c", "sys_g", "a" if k < 6 else "b", 98, 102)

    res = analyze_multi_family_arena(
        {"claude": raw_c, "gemini": raw_g, "openai": raw_o},
        systems,
        system_families=fams,
        anchor_family="openai",
        boots=40,
    )
    assert res["families"] == ["claude", "gemini", "openai"]
    assert set(res["pairwise_cross_family"]) == {"claude__vs__gemini", "claude__vs__openai", "gemini__vs__openai"}
    assert res["self_preference_dual"]["spi_pp"] > 40.0
    assert res["anchor_bias"]["anchor"] == "openai"
    # Both Claude and Gemini show positive own-family bias relative to neutral OpenAI anchor
    assert res["anchor_bias"]["judges"]["claude"]["own_family_bias_pp"] > 10.0
    assert res["anchor_bias"]["judges"]["gemini"]["own_family_bias_pp"] > 5.0
    assert res["pooled_elo"]["table"][-1]["system"] == "sys_dm"


@pytest.mark.parametrize("cat,expected", [
    ("source_variant", "SRC"),
    ("syntax_role", "GRAM"),
    ("negation_polarity", "GRAM"),
    ("terminology", "TERM"),
    ("entity_number", "TERM"),
    ("doctrinal_term", "DOCT"),
    ("doctrinal_precision", "DOCT"),
    ("addition", "ADD"),
    ("injection", "ADD"),
    ("omission", "OM"),
    ("untranslated", "OM"),
    ("script_mantra", "SKT"),
    ("script_hygiene", "SKT"),
    ("calque_fluency", "FLU"),
    ("register_honorific", "REG"),
    ("style", "REG"),
])
def test_v42_mqm_category_mapping(cat, expected):
    assert map_to_v42_mqm(cat) == expected
