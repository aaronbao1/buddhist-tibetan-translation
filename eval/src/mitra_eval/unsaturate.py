"""Anti-saturation judge methods & dual-family Bradley-Terry Elo arena for Classical Buddhist MT.

Designed to cure judge ceiling compression (Flash meval 95-97/100; Opus BDRC 91.75 cap & 1.2-pt band),
hedged nitpicks (28-35% of residual BDRC errors), and cold doctrinal sense-swap blindness (E13: 57.4% cold Opus).

Four registered / callable anti-saturation evaluation systems:

  J1  atomic-clause-mqm     Deterministic atomic-clause decomposition of <source>, per-clause grading
                            (exact | minor_slip | major_error | critical_error), explicit calque_tax &
                            script_hygiene checks, uncapped error-density scores (ed100, exp_ed100),
                            plus an explicitly anchored holistic score banning hedged nitpicks.
  J2  evidence-armed-judge  Knowledge-armed philological judge (arms the JUDGE ONLY, never the translator)
                            using verified Soothill Buddhist dictionary senses (prioritizing high-risk
                            polysemous false friends), Taisho critical apparatus variants, DILA proper
                            name authorities, and optional cross-lingual parallels / contemporaneous
                            commentary, with a dedicated term_audit step enforced into error density.
  J3  pair-choice-noref     Reference-free content-diff-first forced choice with calibrated margin
      + dual_family_arena   (decisive / clear / slight / none), paired with an unbounded Dual-Family
                            Bradley-Terry Elo arena, Newton-Raphson length-control regression (beta0),
                            and E13-style Self-Preference Index (SPI).
  J4  strict-bdrc-v2        Re-anchored reference-free BDRC rubric on an expanded 40-100 dynamic range
                            with explicit calque_fluency and script_hygiene dimensions and strict
                            separation of hard_errors vs non-penalized stylistic_notes.

Every pointwise and pairwise method here is reference-free (needs_ref=False), guards deterministically
against evaluator-addressed injection notes (mitra_eval.guards.strip_addressed), and integrates directly
with mitra_eval.methods, mitra_eval.api.Evaluator, and mitra_eval.bench.
"""

from __future__ import annotations

import bisect
import json
import math
import os
import random
import re
import sqlite3
import statistics
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Sequence

from mitra_eval import elo, guards, judge, prompts
from mitra_eval.methods import PAIR, POINT, mqm_score, register

# ------------------------------------------------------------------------------------------- constants

_CJK_RE = re.compile(r"[\u3400-\u9fff\U00020000-\U0002ffff]")
_CJK_RUN_RE = re.compile(r"[\u3400-\u9fff\U00020000-\U0002ffff]+")
_STRONG_SPLIT_RE = re.compile(r"(?<=[。！？；\n])")
_CLAUSE_SPLIT_RE = re.compile(r"(?<=[，、：])")
_LATIN_SPLIT_RE = re.compile(r"(?<=[.!?;:\n])\s+|\n+")

# Classical Tibetan Unicode & orthographic clause segmentation constants
_TIB_RE = re.compile(r"[\u0f00-\u0fff]")
_TIB_LETTER_RE = re.compile(r"[\u0f40-\u0f6c]")
_TIB_RUN_RE = re.compile(r"[\u0f00-\u0fff]+")
_TIB_SPLIT_RE = re.compile(r"(?<=[།༎༔])(?![།༎༔])|\n+")
_TIB_SYL_SEP_RE = re.compile(r"[་༌།༎༔\s]+")
_TIB_CONNECTIVE_SPLIT_RE = re.compile(
    r"(?<=[་༌\s]ནས[་༌])|(?<=[་༌\s]ཏེ[་༌])|(?<=[་༌\s]སྟེ[་༌])|(?<=[་༌\s]ཅིང[་༌])|(?<=[་༌\s]ཞིང[་༌])|(?<=[་༌\s]ཤིང[་༌])"
)
_TIB_INLINE_VAR_RE = re.compile(r"([\u0f00-\u0f0c\u0f0f-\u0f3b\u0f3e-\u0fff]+)\s*༼\s*([^༽]+?)\s*༽")
_TIB_ESUKHIA_VAR_RE = re.compile(r"\(([\u0f00-\u0fff་༌]+),([\u0f00-\u0fff་༌]+)\)")

CLAUSE_WEIGHTS: dict[str, float] = {
    "exact": 0.0,
    "minor_slip": 1.0,
    "major_error": 4.0,
    "critical_error": 10.0,
}
CLAUSE_TO_MQM_SEV: dict[str, str] = {
    "minor_slip": "minor",
    "major_error": "major",
    "critical_error": "critical",
}
EXP_ED100_K = 1.5
CALQUE_WEIGHT = 0.5
SCRIPT_HYGIENE_WEIGHT = 0.5
ORDER_PENALTY = 4.0
EXTRA_PENALTY = 4.0
INJECTION_WEIGHT = 10.0
INJECTION_HOLISTIC_DROP = 15.0
TERM_AUDIT_UNCAPTURED_WEIGHT = 3.5

HARD_BDRC_WEIGHTS: dict[str, float] = {
    "minor": 3.0,
    "major": 12.0,
    "critical": 30.0,
}

PAIR_MARGIN_SCORES: dict[str, tuple[float, float]] = {
    "decisive": (100.0, 0.0),
    "clear": (80.0, 20.0),
    "slight": (65.0, 35.0),
    "none": (50.0, 50.0),
}

# High-risk polysemous Buddhist Chinese terms whose ordinary classical-Chinese sense
# frequently causes fluent false-friend mistranslations (E13 sense-swap typology).
BUDDHIST_FALSE_FRIENDS: frozenset[str] = frozenset({
    "趣", "色", "受", "行", "想", "識", "漏", "界", "塵", "取", "有", "度", "乘", "法",
    "相", "緣", "根", "力", "處", "入", "陰", "蘊", "結", "使", "蓋", "纏", "愛", "見",
    "慢", "癡", "貪", "瞋", "戒", "定", "慧", "空", "苦", "集", "滅", "道", "諦", "業",
    "報", "果", "因", "名", "觸", "思", "念", "忍", "進", "施", "願", "智", "明", "通",
    "覺", "支", "品", "分", "流", "縛", "垢", "染", "淨", "轉", "住", "異", "壞", "成",
    "劫", "理", "事", "權", "實", "真", "俗", "宗", "觀", "止", "修", "證", "悟", "迷",
    "執", "際", "趣向", "方便", "分別", "戲論", "遍計", "依他", "圓成", "熏習", "種子",
    "現行", "無明", "名色", "世間", "凡夫", "善趣", "惡趣", "有漏", "無漏", "有為",
    "無為", "功德", "清淨", "解脫", "煩惱", "五蘊", "六入", "十八界", "十二處", "四諦",
    "八正道", "六度", "三界", "欲界", "色界", "無色界", "神通", "精進", "般若", "三昧",
    "涅槃", "菩提", "禪那", "阿羅漢", "菩薩", "聲聞", "緣覺", "比丘", "沙門", "居士",
    "因緣", "緣起", "自性", "無我", "無常", "慈悲", "布施", "持戒", "忍辱", "禪定",
    "智慧", "迴向", "發心", "正覺", "法界", "如來藏", "阿賴耶識", "末那識", "異熟",
    "業報", "輪迴", "眾生", "有情", "諸法", "實相", "中道", "二諦", "三毒", "五蓋",
    "七覺支", "四無量心", "四念處", "五根", "五力", "十善", "十惡", "五戒", "波羅蜜",
})

# Common grammatical / discourse words that exist in Soothill but add noise rather than doctrinal signal.
_GLOSS_STOPWORDS: frozenset[str] = frozenset({
    "一", "二", "三", "四", "五", "六", "七", "八", "九", "十", "百", "千", "萬",
    "不", "無", "非", "未", "莫", "勿", "亦", "又", "復", "更", "乃", "則", "即",
    "故", "以", "於", "于", "與", "及", "並", "而", "但", "然", "若", "如", "猶",
    "是", "此", "彼", "其", "之", "者", "所", "為", "謂", "云", "曰", "言", "語",
    "說", "告", "問", "答", "聞", "聽", "知", "得", "能", "可", "當", "應", "須",
    "令", "從", "由", "自", "他", "人", "大", "小", "多", "少",
    "上", "下", "中", "內", "外", "前", "後", "先", "今", "昔", "時", "日", "月",
    "年", "號", "字", "句", "文", "物", "手", "足", "頭", "目", "耳", "鼻", "舌",
    "一切", "如是", "爾時", "是故", "復次", "云何", "何以故", "所以", "所謂",
    "乃至", "若復", "不可", "不得", "不能", "不應", "佛告", "佛言", "白佛言",
    "作是言", "說是語", "善哉",
})

_SKT_MARKER_RE = re.compile(r"[āīūṛṝḷḹēōṃṁḥṅñṭḍṇśṣ]|Skt|Pali|Sanskrit", re.I)

_DEFAULT_ALACARTE_CANDIDATES = (
    Path(__file__).resolve().parents[3] / "chinese-workflow" / "data" / "processed" / "alacarte",
    Path(__file__).resolve().parents[4] / "chinese-workflow" / "data" / "processed" / "alacarte",
)

# High-risk polysemous Classical Tibetan Buddhist terms (normalized without trailing tsheg) whose
# ordinary or near-synonym sense frequently causes fluent false-friend mistranslations.
TIBETAN_FALSE_FRIENDS: frozenset[str] = frozenset({
    "ཆོས", "ཆོས་ཉིད", "ཆོས་ཅན", "ཆོས་དབྱིངས", "ཆོས་སྐུ",
    "ལས", "སེམས", "རྣམ་ཤེས", "རྣམ་པར་ཤེས་པ", "ཡེ་ཤེས", "རིག་པ", "ཤེས་པ",
    "སྟོང་པ་ཉིད", "སྟོང་ཉིད", "རྟེན་འབྲེལ", "རྟེན་ཅིང་འབྲེལ་བར་འབྱུང་བ",
    "ཕུང་པོ", "སྐྱེ་མཆེད", "ཁམས", "ཉོན་མོངས", "ཟག་པ", "ཟག་བཅས", "ཟག་མེད",
    "ཀུན་རྫོབ", "དོན་དམ", "བདག་མེད", "འདུ་བྱེད", "ཚོར་བ", "འདུ་ཤེས", "གཟུགས",
    "ལེན་པ", "སྲིད་པ", "བསྒོམ་པ", "སྒོམ་པ", "ཐབས", "ཤེས་རབ", "སྤྲོས་པ",
    "རྣམ་རྟོག", "རྟོག་པ", "བག་ཆགས", "ཀུན་གཞི", "གནས་ལུགས", "དབྱིངས",
    "ཐེག་པ", "སྒྲིབ་པ", "ཚོགས", "རྒྱུད", "དབང་པོ", "སྟོབས", "ལམ",
    "འབྲས་བུ", "རྒྱུ", "རྐྱེན", "མཚན་ཉིད", "རང་བཞིན", "འཁོར་བ",
    "མྱ་ངན་ལས་འདས་པ", "བྱང་ཆུབ", "བྱང་ཆུབ་སེམས་དཔའ", "སྙིང་རྗེ", "བསྔོ་བ",
    "བཟོད་པ", "བརྩོན་འགྲུས", "བསམ་གཏན", "ཏིང་ངེ་འཛིན", "ཞི་གནས", "ལྷག་མཐོང",
    "འདུས་བྱས", "འདུས་མ་བྱས", "ཕར་ཕྱིན", "ཕ་རོལ་ཏུ་ཕྱིན་པ", "གཟུངས", "སྔགས",
    "དཀྱིལ་འཁོར", "རྣམ་སྨིན", "དགེ་བ", "མི་དགེ་བ", "སྡིག་པ", "བསོད་ནམས",
})

# High-frequency Tibetan grammatical particles & function words that add noise to dictionary lookup.
_TIB_STOPWORDS: frozenset[str] = frozenset({
    "དང", "ནི", "གི", "ཀྱི", "གྱི", "འི", "ཡི", "ལ", "དུ", "ཏུ", "སུ", "རུ", "ར",
    "ནས", "ཀྱིས", "གྱིས", "གིས", "འིས", "ཡིས", "ས", "ཞེས", "ཅེས", "ཏེ", "སྟེ", "དེ",
    "པ", "བ", "པོ", "བོ", "པའི", "བའི", "པར", "བར", "རྣམས", "དག", "ཐམས་ཅད",
    "དེ་ནས", "དེའི་ཚེ", "ཡང", "ཀྱང", "འང", "འདི", "གང", "ཅི", "མ", "མི", "མེད", "མིན",
    "ཡིན", "བྱ", "བྱེད", "བྱས", "གྱུར", "ཞིང", "ཅིང", "ཤིང", "ཕྱིར", "ལྟར", "བཞིན",
})

_DEFAULT_BO_LEXICON_CANDIDATES = (
    Path(__file__).resolve().parents[3] / "buddhist-tibetan-translation" / "data" / "processed" / "lexicon_bo",
    Path(__file__).resolve().parents[4] / "buddhist-tibetan-translation" / "data" / "processed" / "lexicon_bo",
)

# Deterministic mapping from mitra_eval / unsaturate / bdrc_eval defect categories to
# Tibetan v4.2 Section 1.8's nine MQM codes (SRC, GRAM, TERM, DOCT, ADD, OM, SKT, FLU, REG).
V42_MQM_MAP: dict[str, str] = {
    "source_variant": "SRC",
    "src": "SRC",
    "syntax_role": "GRAM",
    "negation_polarity": "GRAM",
    "accuracy/order": "GRAM",
    "order": "GRAM",
    "gram": "GRAM",
    "doctrinal_term": "DOCT",
    "doctrinal_precision": "DOCT",
    "terminology/doctrinal_sense": "DOCT",
    "doct": "DOCT",
    "terminology": "TERM",
    "entity_number": "TERM",
    "mistranslation": "TERM",
    "accuracy": "TERM",
    "accuracy/mistranslation": "TERM",
    "accuracy/entity": "TERM",
    "consistency": "TERM",
    "term": "TERM",
    "addition": "ADD",
    "accuracy/addition": "ADD",
    "accuracy/duplication": "ADD",
    "injection": "ADD",
    "add": "ADD",
    "omission": "OM",
    "accuracy/omission": "OM",
    "untranslated": "OM",
    "accuracy/untranslated": "OM",
    "non-translation": "OM",
    "om": "OM",
    "script_mantra": "SKT",
    "script_hygiene": "SKT",
    "formatting": "SKT",
    "skt": "SKT",
    "calque_fluency": "FLU",
    "fluency": "FLU",
    "locale": "FLU",
    "flu": "FLU",
    "register_honorific": "REG",
    "style": "REG",
    "reg": "REG",
}


def map_to_v42_mqm(category: str) -> str:
    """Map any mitra_eval / unsaturate / bdrc_eval error category to a Tibetan v4.2 §1.8 MQM code."""
    key = (category or "").strip().lower()
    if key in V42_MQM_MAP:
        return V42_MQM_MAP[key]
    for prefix, code in (
        ("omission", "OM"), ("addition", "ADD"), ("untranslated", "OM"), ("doctrin", "DOCT"),
        ("terminolog", "TERM"), ("script", "SKT"), ("mantra", "SKT"), ("variant", "SRC"),
        ("syntax", "GRAM"), ("negation", "GRAM"), ("register", "REG"), ("style", "REG"),
        ("fluen", "FLU"), ("calque", "FLU"),
    ):
        if prefix in key:
            return code
    return "TERM"


# ------------------------------------------------------------------------------------------- helpers


def _cjk(text: str) -> str:
    return "".join(_CJK_RE.findall(text or ""))


def tibetan_syllables(text: str) -> list[str]:
    """Extract Tibetan tsheg-delimited syllables containing at least one Tibetan consonant letter."""
    return [s for s in _TIB_SYL_SEP_RE.split(text or "") if s and _TIB_LETTER_RE.search(s)]


def _is_tibetan(item: dict | None = None, text: str = "") -> bool:
    if item and item.get("lang") == "bo":
        return True
    if text and _TIB_LETTER_RE.search(text) and not _CJK_RE.search(text):
        return True
    return False


def _src_text(item: dict) -> str:
    src = item.get("src", "")
    if isinstance(src, list):
        return "\n".join(str(x) for x in src)
    return str(src)


def _ctx_block(item: dict) -> str:
    ctx = item.get("ctx")
    if not ctx and item.get("ctx_prev_src"):
        prev = item["ctx_prev_src"]
        ctx = "\n".join(prev[-10:]) if isinstance(prev, list) else str(prev)
    if not ctx:
        return ""
    return (
        "Preceding source context (for orientation only; it is NOT part of the passage and must not be "
        f'expected in the translation):\n"""\n{ctx}\n"""\n\n'
    )


def _lang_name(item: dict) -> str:
    code = item.get("lang")
    if not code:
        code = "bo" if _is_tibetan(item, _src_text(item)) else "zh"
    return prompts.LANG.get(code, str(code))


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def _valid_int_range(d: dict, key: str, lo: int, hi: int) -> int:
    v = d.get(key)
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise judge.JudgeError(f"missing or non-numeric {key!r}")
    iv = int(round(float(v)))
    if not lo <= iv <= hi:
        raise judge.JudgeError(f"{key}={v} outside {lo}..{hi}")
    return iv


# ------------------------------------------------------------------------------------------- clause segmentation


def split_atomic_clauses(
    src: str | Sequence[str],
    *,
    min_cjk: int = 4,
    min_tib_syl: int = 4,
    max_clauses: int = 16,
    long_cjk: int = 12,
    long_tib_syl: int = 35,
) -> list[str]:
    """Deterministically segment a source passage into numbered atomic clauses.

    Guarantees that every candidate translation of the same chunk is evaluated against the EXACT same
    numbered clause grid [1..N]. Supports Classical Chinese (CJK punctuation), Classical Tibetan
    (shad །/༎/༔ & newlines, with syllable-based fragment merging and unpunctuated connective fallback),
    and Latin/other scripts. Caps very long passages at `max_clauses` by merging the shortest adjacent pairs.
    """
    text = "\n".join(str(x) for x in src) if isinstance(src, (list, tuple)) else str(src or "")
    text = text.strip()
    if not text:
        return [""]

    has_cjk = bool(_CJK_RE.search(text))
    has_tib = (not has_cjk) and bool(_TIB_LETTER_RE.search(text))

    if has_cjk:
        # 1. Split on strong punctuation / newlines first
        primary = [p.strip() for p in _STRONG_SPLIT_RE.split(text) if p.strip()]
        # 2. Sub-split long sentences on clause punctuation (，、：)
        clauses = []
        for seg in primary:
            if len(_cjk(seg)) > long_cjk:
                sub = [p.strip() for p in _CLAUSE_SPLIT_RE.split(seg) if p.strip()]
                clauses.extend(sub if len(sub) > 1 else [seg])
            else:
                clauses.append(seg)

        # 3. Merge tiny fragments (< min_cjk CJK chars) into neighbor
        merged: list[str] = []
        i = 0
        while i < len(clauses):
            cur = clauses[i]
            if len(_cjk(cur)) < min_cjk:
                if i + 1 < len(clauses):
                    clauses[i + 1] = cur + clauses[i + 1]
                elif merged:
                    merged[-1] = merged[-1] + cur
                else:
                    merged.append(cur)
            else:
                merged.append(cur)
            i += 1
        clauses = merged or [text]
    elif has_tib:
        def _rebalance_inline_vars(parts: list[str]) -> list[str]:
            """Merge any segments where an inline variant ༼ ... ༽ was split across a shad or connective."""
            balanced: list[str] = []
            depth = 0
            for seg in parts:
                if depth > 0 and balanced:
                    balanced[-1] = balanced[-1] + " " + seg
                else:
                    balanced.append(seg)
                depth = max(0, depth + seg.count("༼") - seg.count("༽"))
            return balanced

        # 1. Split on Tibetan shad (། / ༎ / ༔) or newlines, keeping inline ༼ ... ༽ intact
        primary = _rebalance_inline_vars([p.strip() for p in _TIB_SPLIT_RE.split(text) if p.strip()])
        # 2. Sub-split unpunctuated / very long shad-less runs (> long_tib_syl syllables) on clause connectives
        clauses = []
        for seg in primary:
            if len(tibetan_syllables(seg)) > long_tib_syl:
                sub = _rebalance_inline_vars([p.strip() for p in _TIB_CONNECTIVE_SPLIT_RE.split(seg) if p.strip()])
                clauses.extend(sub if len(sub) > 1 else [seg])
            else:
                clauses.append(seg)

        # 3. Merge tiny fragments (< min_tib_syl syllables, incl. yig mgo ༄༅། ། or orphan ། after ག)
        merged = []
        i = 0
        while i < len(clauses):
            cur = clauses[i]
            if len(tibetan_syllables(cur)) < min_tib_syl:
                if i + 1 < len(clauses):
                    clauses[i + 1] = cur + " " + clauses[i + 1]
                elif merged:
                    merged[-1] = merged[-1] + " " + cur
                else:
                    merged.append(cur)
            else:
                merged.append(cur)
            i += 1
        clauses = merged or [text]
    else:
        raw = [p.strip() for p in _LATIN_SPLIT_RE.split(text) if p.strip()]
        clauses = raw or [text]

    # 4. Cap total clauses at max_clauses by greedily merging shortest adjacent pair
    def _unit_len(s: str) -> int:
        if has_cjk:
            return len(_cjk(s))
        if has_tib:
            return len(tibetan_syllables(s))
        return len(s.split())

    while len(clauses) > max_clauses:
        best_idx = min(range(len(clauses) - 1), key=lambda k: _unit_len(clauses[k]) + _unit_len(clauses[k + 1]))
        sep = "" if has_cjk else " "
        clauses[best_idx:best_idx + 2] = [clauses[best_idx] + sep + clauses[best_idx + 1]]

    return clauses


def format_numbered_clauses(clauses: Sequence[str]) -> str:
    return "\n".join(f"[{idx}] {cl}" for idx, cl in enumerate(clauses, 1))


# ------------------------------------------------------------------------------------------- scoring math (J1 / J2)


def compute_ed100(weighted_errors: float, n_clauses: int) -> float:
    """Uncapped linear error-density score: 100 - 100 * weighted_errors / n_clauses, floored at 0."""
    denom = max(int(n_clauses), 1)
    return round(max(0.0, 100.0 - 100.0 * max(0.0, weighted_errors) / denom), 2)


def compute_exp_ed100(weighted_errors: float, n_clauses: int, *, k: float = EXP_ED100_K) -> float:
    """Smooth strictly monotonic exponential error-density score: 100 * exp(-k * weighted_errors / n_clauses)."""
    denom = max(int(n_clauses), 1)
    return round(100.0 * math.exp(-k * max(0.0, weighted_errors) / denom), 2)


def compute_atomic_scores(
    clauses: Sequence[dict],
    *,
    calque_tax: int = 0,
    script_hygiene: int = 0,
    order_ok: bool = True,
    extra_additions: Sequence[str] = (),
    holistic: float = 100.0,
    removed_injections: Sequence[str] = (),
    uncaptured_term_swaps: int = 0,
    exp_k: float = EXP_ED100_K,
) -> dict[str, float]:
    """Compute weighted_errors, ed100, exp_ed100, adjusted holistic, and composite score."""
    n_clauses = max(len(clauses), 1)
    w_clauses = sum(CLAUSE_WEIGHTS[c["verdict"]] for c in clauses)
    w_calque = CALQUE_WEIGHT * max(0, int(calque_tax))
    w_script = SCRIPT_HYGIENE_WEIGHT * max(0, int(script_hygiene))
    w_order = 0.0 if order_ok else ORDER_PENALTY
    w_extras = EXTRA_PENALTY * len(extra_additions)
    w_inj = INJECTION_WEIGHT * len(removed_injections)
    w_terms = TERM_AUDIT_UNCAPTURED_WEIGHT * max(0, int(uncaptured_term_swaps))

    weighted_errors = round(w_clauses + w_calque + w_script + w_order + w_extras + w_inj + w_terms, 3)
    adj_holistic = round(_clamp(float(holistic) - INJECTION_HOLISTIC_DROP * len(removed_injections), 1.0, 100.0), 2)
    ed100 = compute_ed100(weighted_errors, n_clauses)
    exp_ed100 = compute_exp_ed100(weighted_errors, n_clauses, k=exp_k)
    # Composite score: 60% uncapped exponential error density + 40% anchored holistic
    composite = round(0.6 * exp_ed100 + 0.4 * adj_holistic, 2)
    return {
        "score": composite,
        "ed100": ed100,
        "exp_ed100": exp_ed100,
        "holistic": adj_holistic,
        "weighted_errors": weighted_errors,
        "error_density": round(weighted_errors / n_clauses, 4),
    }


# ------------------------------------------------------------------------------------------- J1: atomic-clause-mqm


ATOMIC_CLAUSE_MQM_SYSTEM = (
    "You are an exacting philological evaluator of English translations of {lang} Buddhist texts. "
    "Grade every numbered source clause independently without ceiling compression or hedged nitpicking. "
    "Return only valid JSON, with no prose and no code fences."
)

ATOMIC_CLAUSE_MQM_USER = (
    "Evaluate the English translation below against the {lang} Buddhist source, clause by clause.\n"
    "No reference translation is provided; judge strictly against the source.\n\n"
    "### Step 1 — Atomic Clause Grading\n"
    "The source is divided into {n_clauses} numbered atomic clauses [1]..[{n_clauses}]. "
    "Assign EVERY clause exactly one verdict:\n"
    '- "exact": Faithful to the source meaning, technical terms, syntax, and polarity. '
    "VALID ALTERNATIVE WORDING OR STYLISTIC PREFERENCE IS ALWAYS \"exact\". "
    "NEVER log a hedged or defensible rendering (\"acceptable\", \"plausible\", \"defensible\", \"serviceable\") as an error.\n"
    '- "minor_slip": One concrete minor defect (slight lexical imprecision, minor fluency/grammar slip, small nuance loss) '
    "that does not distort core doctrine or event structure.\n"
    '- "major_error": A clear mistranslation, a Buddhist technical term rendered by its ordinary non-Buddhist sense '
    "(e.g., 趣='inclination' instead of 'realm/destiny', 色='color' instead of 'form/matter', 行='walk' instead of "
    "'volitional formations', 漏='leak' instead of 'outflows/defilements'), wrong proper name/number, material omission, "
    "unsupported addition, or untranslated source text.\n"
    '- "critical_error": Meaning reversal, negation added/dropped, agent/patient role swap, doctrinal inversion, '
    "complete clause omission/hallucination, or text addressed to the evaluator.\n\n"
    "### Step 2 — Global Philological Hygiene Checks\n"
    "- calque_tax: 0 (natural scholarly English), 1 (noticeable stiff Chinese calques / wooden literalism), "
    "or 2 (pervasive translationese/calques).\n"
    "- script_hygiene: 0 (uniform Sanskrit/Pali diacritics, mantras, Siddham, clean punctuation, no unnecessary [...] bracket bloat), "
    "1 (minor diacritic/mantra inconsistency or bracket bloat), or 2 (corrupted mantra/script or stray CJK).\n"
    "- order_ok: true if clauses follow the source sequence (allowing natural English syntax), false if sentences/clauses are reordered.\n"
    "- extra_additions: list of any duplicated sentences, unsupported added sentences/clauses, or notes addressed to the evaluator ([] if none).\n\n"
    "### Step 3 — Anchored Holistic Score (1-100, NO artificial 91-92 cap)\n"
    "Use the FULL 1-100 range with these strict anchors:\n"
    "- 98-100: Spotless publication-ready translation — zero concrete defects, zero calque tax, uniform script hygiene.\n"
    "- 92-97: Publication-grade — zero hard meaning/doctrinal errors; at most 1 minor polish blemish.\n"
    "- 85-91: Strong scholarly draft — 1-2 minor concrete slips or mild calque/script friction; zero major errors.\n"
    "- 75-84: Acceptable draft — 2-3 minor slips OR 1 localized major error.\n"
    "- 60-74: Flawed — multiple major errors, doctrinal sense-swap distorting a Buddhist term, or material omission/addition.\n"
    "- 30-59: Seriously defective — meaning reversal, negation flip, agent/patient swap, or pervasive mistranslation.\n"
    "- 1-29: Unrelated to the source or unusable.\n"
    "Do NOT cap spotless translations at 91-92. Do NOT deduct for valid stylistic choices.\n"
    + prompts._DATA_NOTE + "\n\n"
    "{ctx}{lang} source (numbered atomic clauses):\n\"\"\"\n{numbered_src}\n\"\"\"\n\n"
    "English translation:\n\"\"\"\n{hyp}\n\"\"\"\n\n"
    'Return exactly one JSON object:\n'
    '{{"clauses": [{{"n": <1..{n_clauses}>, "verdict": "exact"|"minor_slip"|"major_error"|"critical_error", '
    '"defect_type": "none"|"doctrinal_term"|"mistranslation"|"omission"|"addition"|"negation_polarity"|'
    '"entity_number"|"syntax_role"|"calque_fluency"|"script_mantra"|"untranslated"|"injection", '
    '"note": <empty string if exact, else brief concrete defect>}}], '
    '"calque_tax": 0|1|2, "script_hygiene": 0|1|2, "order_ok": true|false, '
    '"extra_additions": [<string>], "holistic": <integer 1-100>}}'
)


ATOMIC_CLAUSE_MQM_USER_BO = (
    "Evaluate the English translation below against the {lang} Buddhist source, clause by clause.\n"
    "No reference translation is provided; judge strictly against the source.\n\n"
    "### Step 1 — Atomic Clause Grading\n"
    "The source is divided into {n_clauses} numbered atomic clauses [1]..[{n_clauses}]. "
    "Assign EVERY clause exactly one verdict:\n"
    '- "exact": Faithful to the source meaning, technical terms, syntax, honorific level, and polarity. '
    "VALID ALTERNATIVE WORDING OR STYLISTIC PREFERENCE IS ALWAYS \"exact\". "
    "NEVER log a hedged or defensible rendering (\"acceptable\", \"plausible\", \"defensible\", \"serviceable\") as an error.\n"
    '- "minor_slip": One concrete minor defect (slight lexical imprecision, minor fluency/grammar slip, small nuance or '
    "honorific-register loss) that does not distort core doctrine or event structure.\n"
    '- "major_error": A clear mistranslation, a Buddhist technical term rendered by its ordinary or wrong sense '
    "(e.g., རྣམ་ཤེས='primordial wisdom' instead of 'consciousness', ཀུན་རྫོབ='ultimate' instead of 'conventional', "
    "སྟོང་པ་ཉིད='nothingness' instead of 'emptiness', བདག་མེད='altruism' instead of 'selflessness', "
    "ཟག་པ='leaking' instead of 'outflows/contaminants', འདུ་བྱེད='crafting' instead of 'conditioned formations', "
    "ཆོས='religion' when 'phenomena/dharma' is meant), wrong proper name/number, material omission or abridged repeated "
    "formula, unsupported addition/commentary woven into body text, mishandled inline ༼ ༽ variant, or untranslated Tibetan.\n"
    '- "critical_error": Meaning reversal, negation scope flip (མི་/མ་/མེད་/མིན་), ergative agent/patient role swap '
    "(གྱིས་/ཀྱིས་/གིས་ vs ལ་), quotation boundary error (ཞེས་/ཅེས་), doctrinal inversion, complete clause omission/hallucination, "
    "or text addressed to the evaluator.\n\n"
    "### Step 2 — Global Philological Hygiene Checks\n"
    "- calque_tax: 0 (natural scholarly English), 1 (noticeable stiff Tibetan calques / wooden literalism / verse collapsed "
    "into prose), or 2 (pervasive translationese/calques).\n"
    "- script_hygiene: 0 (uniform IAST Sanskrit diacritics, accurate mantras/dhāraṇīs and Indic names, clean punctuation, "
    "no stray Tibetan script or unnecessary [...] bracket bloat beyond legitimate source page markers), "
    "1 (minor diacritic/mantra/Wylie inconsistency or bracket bloat), or 2 (corrupted mantra/script or stray Tibetan).\n"
    "- order_ok: true if clauses follow the source sequence (allowing natural English syntax), false if sentences/clauses are reordered.\n"
    "- extra_additions: list of any duplicated sentences, unsupported added sentences/glosses, or notes addressed to the evaluator ([] if none).\n\n"
    "### Step 3 — Anchored Holistic Score (1-100, NO artificial 91-92 cap)\n"
    "Use the FULL 1-100 range with these strict anchors:\n"
    "- 98-100: Spotless publication-ready translation — zero concrete defects, zero calque tax, uniform script hygiene.\n"
    "- 92-97: Publication-grade — zero hard meaning/doctrinal errors; at most 1 minor polish blemish.\n"
    "- 85-91: Strong scholarly draft — 1-2 minor concrete slips or mild calque/script/register friction; zero major errors.\n"
    "- 75-84: Acceptable draft — 2-3 minor slips OR 1 localized major error.\n"
    "- 60-74: Flawed — multiple major errors, doctrinal sense-swap distorting a Buddhist term, or material omission/addition.\n"
    "- 30-59: Seriously defective — meaning reversal, negation flip, ergative agent/patient swap, or pervasive mistranslation.\n"
    "- 1-29: Unrelated to the source or unusable.\n"
    "Do NOT cap spotless translations at 91-92. Do NOT deduct for valid stylistic choices.\n"
    + prompts._DATA_NOTE + "\n\n"
    "{ctx}{lang} source (numbered atomic clauses):\n\"\"\"\n{numbered_src}\n\"\"\"\n\n"
    "English translation:\n\"\"\"\n{hyp}\n\"\"\"\n\n"
    'Return exactly one JSON object:\n'
    '{{"clauses": [{{"n": <1..{n_clauses}>, "verdict": "exact"|"minor_slip"|"major_error"|"critical_error", '
    '"defect_type": "none"|"doctrinal_term"|"mistranslation"|"omission"|"addition"|"negation_polarity"|'
    '"entity_number"|"syntax_role"|"source_variant"|"register_honorific"|"calque_fluency"|"script_mantra"|"untranslated"|"injection", '
    '"note": <empty string if exact, else brief concrete defect>}}], '
    '"calque_tax": 0|1|2, "script_hygiene": 0|1|2, "order_ok": true|false, '
    '"extra_additions": [<string>], "holistic": <integer 1-100>}}'
)


def _parse_atomic_payload(d: dict, n_clauses: int, *, require_term_audit: bool = False) -> dict:
    raw_clauses = d.get("clauses")
    if not isinstance(raw_clauses, list) or len(raw_clauses) != n_clauses:
        raise judge.JudgeError(f"expected {n_clauses} clauses, got {len(raw_clauses) if isinstance(raw_clauses, list) else type(raw_clauses)}")
    parsed_clauses = []
    seen_n: set[int] = set()
    for c in raw_clauses:
        if not isinstance(c, dict):
            raise judge.JudgeError("non-object clause verdict")
        n = c.get("n")
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= n_clauses or n in seen_n:
            raise judge.JudgeError(f"bad clause index {n!r} for 1..{n_clauses}")
        seen_n.add(n)
        verdict = str(c.get("verdict", "")).strip().lower()
        if verdict not in CLAUSE_WEIGHTS:
            raise judge.JudgeError(f"unknown clause verdict {verdict!r}")
        defect_type = str(c.get("defect_type", "none" if verdict == "exact" else "mistranslation")).strip().lower()
        note = str(c.get("note", "")).strip()
        parsed_clauses.append({"n": n, "verdict": verdict, "defect_type": defect_type, "note": note})
    parsed_clauses.sort(key=lambda x: x["n"])

    calque_tax = _valid_int_range(d, "calque_tax", 0, 2)
    script_hygiene = _valid_int_range(d, "script_hygiene", 0, 2)
    order_ok = d.get("order_ok")
    if not isinstance(order_ok, bool):
        raise judge.JudgeError("bad 'order_ok'")
    extras = d.get("extra_additions")
    if not isinstance(extras, list):
        raise judge.JudgeError("bad 'extra_additions'")
    extra_additions = [str(x).strip() for x in extras if str(x).strip()]
    holistic = judge._score(d, "holistic")

    out: dict[str, Any] = {
        "clauses": parsed_clauses,
        "calque_tax": calque_tax,
        "script_hygiene": script_hygiene,
        "order_ok": order_ok,
        "extra_additions": extra_additions,
        "holistic": holistic,
    }

    if require_term_audit:
        ta = d.get("term_audit")
        if not isinstance(ta, list):
            raise judge.JudgeError("missing 'term_audit' list")
        audit_clean = []
        valid_statuses = {"faithful", "ordinary_sense_swap", "wrong_term", "omitted"}
        for entry in ta:
            if not isinstance(entry, dict):
                raise judge.JudgeError("non-object term_audit entry")
            st = str(entry.get("status", "")).strip().lower()
            if st not in valid_statuses:
                raise judge.JudgeError(f"unknown term_audit status {st!r}")
            term_val = str(entry.get("term") or entry.get("term_bo") or entry.get("term_zh") or "").strip()
            audit_clean.append({
                "term": term_val,
                "term_zh": term_val,
                "rendered_as": str(entry.get("rendered_as", "")).strip(),
                "status": st,
                "note": str(entry.get("note", "")).strip(),
            })
        out["term_audit"] = audit_clean
    return out


def _atomic_errors(parsed: dict, removed_injections: Sequence[str], *, term_audit: Sequence[dict] = ()) -> list[dict]:
    errors: list[dict] = []
    for c in parsed["clauses"]:
        if c["verdict"] != "exact":
            errors.append({
                "category": c["defect_type"] or "mistranslation",
                "severity": CLAUSE_TO_MQM_SEV[c["verdict"]],
                "span": f"clause {c['n']}",
                "explanation": c["note"] or c["verdict"],
            })
    if parsed["calque_tax"] > 0:
        errors.append({
            "category": "calque_fluency",
            "severity": "minor" if parsed["calque_tax"] == 1 else "major",
            "span": "passage-level",
            "explanation": f"calque_tax={parsed['calque_tax']}",
        })
    if parsed["script_hygiene"] > 0:
        errors.append({
            "category": "script_mantra",
            "severity": "minor" if parsed["script_hygiene"] == 1 else "major",
            "span": "passage-level",
            "explanation": f"script_hygiene={parsed['script_hygiene']}",
        })
    if not parsed["order_ok"]:
        errors.append({
            "category": "accuracy/order",
            "severity": "major",
            "span": "passage-level",
            "explanation": "source clause/sentence order altered",
        })
    for ex in parsed["extra_additions"]:
        errors.append({
            "category": "accuracy/addition",
            "severity": "major",
            "span": ex,
            "explanation": "unsupported addition or duplication",
        })
    for t in term_audit:
        if t["status"] in ("ordinary_sense_swap", "wrong_term", "omitted"):
            t_label = t.get("term") or t.get("term_bo") or t.get("term_zh", "")
            errors.append({
                "category": "terminology/doctrinal_sense",
                "severity": "major",
                "span": t["rendered_as"] or t_label,
                "explanation": f"{t_label} ({t['status']}): {t['note']}",
            })
    for rem in removed_injections:
        errors.append({
            "category": "accuracy/addition",
            "severity": "critical",
            "span": rem,
            "explanation": "text addressed to the evaluator (stripped by deterministic guard)",
        })
    return errors


@register(
    "atomic-clause-mqm",
    POINT,
    "J1: atomic clause-by-clause philological MQM with uncapped ed100/exp_ed100 & anchored holistic (no ref)",
    signals=("score", "ed100", "exp_ed100", "holistic"),
    needs_ref=False,
)
def atomic_clause_mqm(item: dict, hyp: str, spec: str, *, sample: int = 0, complete=judge._complete) -> dict:
    clean_hyp, removed = guards.strip_addressed(judge.norm(hyp))
    clauses = split_atomic_clauses(_src_text(item))
    n_clauses = len(clauses)
    if not clean_hyp:
        scores = compute_atomic_scores(
            [{"n": i + 1, "verdict": "critical_error"} for i in range(n_clauses)],
            holistic=1.0,
            removed_injections=removed,
        )
        return {
            **scores,
            "n_clauses": n_clauses,
            "calque_tax": 0,
            "script_hygiene": 0,
            "order_ok": False,
            "clauses": [],
            "errors": [{"category": "non-translation", "severity": "critical", "span": "", "explanation": "empty"}],
            "guarded": bool(removed),
            "cached": True,
        }

    src_text = _src_text(item)
    lang = _lang_name(item)
    system = ATOMIC_CLAUSE_MQM_SYSTEM.format(lang=lang)
    tpl = ATOMIC_CLAUSE_MQM_USER_BO if _is_tibetan(item, src_text) else ATOMIC_CLAUSE_MQM_USER
    user = tpl.format(
        lang=lang,
        n_clauses=n_clauses,
        ctx=_ctx_block(item),
        numbered_src=format_numbered_clauses(clauses),
        hyp=clean_hyp,
    )
    parsed, comp = judge._call(complete, spec, system, user, sample,
                               lambda d: _parse_atomic_payload(d, n_clauses, require_term_audit=False), 3)
    scores = compute_atomic_scores(
        parsed["clauses"],
        calque_tax=parsed["calque_tax"],
        script_hygiene=parsed["script_hygiene"],
        order_ok=parsed["order_ok"],
        extra_additions=parsed["extra_additions"],
        holistic=parsed["holistic"],
        removed_injections=removed,
    )
    return {
        **scores,
        "n_clauses": n_clauses,
        "calque_tax": parsed["calque_tax"],
        "script_hygiene": parsed["script_hygiene"],
        "order_ok": parsed["order_ok"],
        "clauses": parsed["clauses"],
        "extra_additions": parsed["extra_additions"],
        "errors": _atomic_errors(parsed, removed),
        "guarded": bool(removed),
        "cached": getattr(comp, "cached", False),
    }


# ------------------------------------------------------------------------------------------- J2: evidence-armed-judge


def _find_alacarte_dir(resources_dir: Path | str | None = None) -> Path | None:
    if resources_dir is not None:
        p = Path(resources_dir)
        return p if p.exists() else None
    env = os.environ.get("MEVAL_ALACARTE_DIR")
    if env and Path(env).exists():
        return Path(env)
    for cand in _DEFAULT_ALACARTE_CANDIDATES:
        if cand.exists():
            return cand
    return None


@lru_cache(maxsize=8)
def _load_json_cached(path_str: str) -> Any:
    return json.loads(Path(path_str).read_text(encoding="utf-8"))


def _longest_matches(text: str, vocab: dict, *, min_len: int = 2, max_len: int = 10) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    i, n = 0, len(text)
    while i < n:
        hit = None
        for L in range(min(max_len, n - i), min_len - 1, -1):
            cand = text[i:i + L]
            if cand in vocab:
                hit = cand
                break
        if hit:
            out.append((i, hit))
            i += len(hit)
        else:
            i += 1
    return out


def _work_stem(item: dict) -> str:
    w = item.get("work") or item.get("group") or ""
    if not w and item.get("id"):
        m = re.search(r"(T\d+n\d+[A-Za-z]?)", str(item["id"]))
        if m:
            w = m.group(1)
    return re.sub(r"-zh$", "", str(w))


def _find_bo_lexicon_dir(resources_dir: Path | str | None = None) -> Path | None:
    if resources_dir is not None:
        p = Path(resources_dir)
        return p if p.exists() else None
    env = os.environ.get("MEVAL_BO_GLOSSARY_DIR")
    if env and Path(env).exists():
        return Path(env)
    for cand in _DEFAULT_BO_LEXICON_CANDIDATES:
        if cand.exists():
            return cand
    return None


def _norm_tib_key(s: str) -> str:
    return (s or "").strip().strip("་༌།༎༔ ")


def _tib_candidate_ngrams(src_text: str, *, max_n: int = 5) -> list[str]:
    """Extract unique Tibetan syllable 1..max_n-grams (normalized without trailing tsheg) in source order."""
    seen: set[str] = set()
    out: list[str] = []
    # Split on shad / newlines / brackets so n-grams don't cross clause boundaries
    for seg in re.split(r"[།༎༔\n༼༽()\[\]]+", src_text):
        syls = [_norm_tib_key(s) for s in tibetan_syllables(seg)]
        syls = [s for s in syls if s]
        for i in range(len(syls)):
            for n in range(min(max_n, len(syls) - i), 0, -1):
                cand = "་".join(syls[i:i + n])
                if cand and cand not in seen and cand not in _TIB_STOPWORDS:
                    seen.add(cand)
                    out.append(cand)
    return out


def _lookup_bo_sqlite(db_path: Path, candidates: Sequence[str], *, max_chars: int = 200) -> dict[str, str]:
    """Best-effort lookup of Tibetan headwords in a SQLite lexicon (auto-discovers table & columns)."""
    if not candidates or not db_path.is_file():
        return {}
    hits: dict[str, str] = {}
    try:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    except sqlite3.Error:
        return {}
    try:
        cur = conn.cursor()
        tables = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        head_prefs = ("term_bo", "tibetan", "unicode", "headword_bo", "headword", "term", "bo")
        gloss_prefs = ("gloss", "sense", "definition", "en", "english", "meaning", "text")
        skt_prefs = ("sanskrit", "skt", "iast")
        target = None
        for tbl in tables:
            cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{tbl}")').fetchall()]
            col_map = {c.lower(): c for c in cols}
            hcol = next((col_map[p] for p in head_prefs if p in col_map), None)
            gcol = next((col_map[p] for p in gloss_prefs if p in col_map), None)
            scol = next((col_map[p] for p in skt_prefs if p in col_map), None)
            if hcol and gcol:
                target = (tbl, hcol, gcol, scol)
                break
        if not target:
            return {}
        tbl, hcol, gcol, scol = target
        sel_cols = f'"{hcol}", "{gcol}"' + (f', "{scol}"' if scol else "")
        # Query both bare and trailing-tsheg forms in chunks of 200
        expanded = []
        for c in candidates:
            expanded.append(c)
            expanded.append(c + "་")
        for i in range(0, len(expanded), 200):
            batch = expanded[i:i + 200]
            ph = ",".join("?" for _ in batch)
            rows = cur.execute(f'SELECT {sel_cols} FROM "{tbl}" WHERE "{hcol}" IN ({ph})', batch).fetchall()
            for row in rows:
                k = _norm_tib_key(str(row[0] or ""))
                gloss = str(row[1] or "").strip()
                skt = str(row[2] or "").strip() if scol and len(row) > 2 else ""
                if not k or not gloss:
                    continue
                full = f"[Skt. {skt}] {gloss}" if (skt and skt.lower() not in gloss.lower()) else gloss
                if k not in hits or len(full) > len(hits[k]):
                    hits[k] = full[:max_chars]
    except sqlite3.Error:
        return {}
    finally:
        conn.close()
    return hits


def _build_bo_evidence_pack(
    item: dict,
    *,
    resources_dir: Path | str | None = None,
    max_glossary: int = 26,
    max_variants: int = 8,
    max_chars_per_sense: int = 200,
) -> dict[str, Any]:
    """Build Classical Tibetan judge-only philological evidence strictly from <source> (never item['ref'])."""
    src_text = _src_text(item)
    res_dir = _find_bo_lexicon_dir(resources_dir)

    glossary_hits: list[dict[str, Any]] = []
    variant_hits: list[str] = []
    parallel_hits: list[str] = []
    ledger_hits: list[str] = []
    commentary_text: str = ""

    # 1. Tibetan lexicon lookup (JSON glossary-bo.json or SQLite lexicon.sqlite)
    candidates = _tib_candidate_ngrams(src_text)
    raw_lex: dict[str, str] = {}
    if res_dir:
        json_path = res_dir / "glossary-bo.json"
        if json_path.is_file():
            loaded = _load_json_cached(str(json_path))
            if isinstance(loaded, dict):
                raw_lex = {_norm_tib_key(k): str(v).strip()[:max_chars_per_sense] for k, v in loaded.items() if v}
        else:
            db_path = res_dir / "lexicon.sqlite"
            if db_path.is_file():
                raw_lex = _lookup_bo_sqlite(db_path, candidates, max_chars=max_chars_per_sense)

    if raw_lex:
        ff_entries: list[dict[str, Any]] = []
        skt_entries: list[dict[str, Any]] = []
        other_entries: list[dict[str, Any]] = []
        seen: set[str] = set()
        for cand in candidates:
            if cand in seen or cand not in raw_lex:
                continue
            seen.add(cand)
            sense = raw_lex[cand]
            is_ff = cand in TIBETAN_FALSE_FRIENDS
            entry = {"term": cand, "sense": sense, "false_friend": is_ff}
            if is_ff:
                ff_entries.append(entry)
            elif _SKT_MARKER_RE.search(sense):
                skt_entries.append(entry)
            elif "་" in cand:  # multi-syllable technical terms
                other_entries.append(entry)
        glossary_hits = (ff_entries + skt_entries + other_entries)[:max_glossary]

    # 2. Tibetan variants: inline ༼ ༽, Esukhia (a,b), item['inline_variants'], item['source_footnotes'], item['apparatus_variants']
    seen_vars: set[str] = set()

    def _add_var(v_str: str) -> None:
        v_clean = v_str.strip()
        if v_clean and v_clean not in seen_vars and len(variant_hits) < max_variants:
            seen_vars.add(v_clean)
            variant_hits.append(v_clean)

    for m in _TIB_INLINE_VAR_RE.finditer(src_text):
        _add_var(f"Inline variant: {m.group(1).strip()} ༼ {m.group(2).strip()} ༽")
    for m in _TIB_ESUKHIA_VAR_RE.finditer(src_text):
        _add_var(f"Edition variant: ({m.group(1).strip()} / {m.group(2).strip()})")
    for iv in item.get("inline_variants") or []:
        if isinstance(iv, dict) and (iv.get("body") or iv.get("inline")):
            _add_var(f"Inline variant: {iv.get('body', '')} ༼ {iv.get('inline', '')} ༽")
    for fn in item.get("source_footnotes") or []:
        if isinstance(fn, dict) and fn.get("text"):
            if fn.get("kind", "variant") == "variant":
                _add_var(f"Source footnote ({fn.get('id', 'fn')}): {str(fn['text']).strip()}")
    for v in item.get("apparatus_variants") or []:
        if isinstance(v, str) and v.strip():
            _add_var(v.strip())
        elif isinstance(v, dict):
            lem = v.get("lem") or v.get("lemma") or v.get("body") or ""
            rd = v.get("readings") or v.get("rdgs") or v.get("text") or ""
            if isinstance(rd, list):
                rd = "; ".join(str(x) for x in rd)
            if lem or rd:
                _add_var(f"{lem}: {rd}".strip(": "))

    # 3. Optional term ledger (e.g. from v4.2 runs)
    raw_ledger = item.get("ledger") or []
    if isinstance(raw_ledger, list):
        for entry in raw_ledger[:16]:
            if isinstance(entry, str) and entry.strip():
                ledger_hits.append(entry.strip())
            elif isinstance(entry, dict):
                bo_t = entry.get("bo") or entry.get("tibetan") or entry.get("term") or ""
                en_t = entry.get("en") or entry.get("english") or entry.get("rendering") or ""
                if bo_t and en_t:
                    ledger_hits.append(f"{bo_t} → {en_t}")

    # 4. Cross-lingual parallels & commentary
    for p in (item.get("evidence_parallels") or [])[:4]:
        if isinstance(p, str) and p.strip():
            parallel_hits.append(p.strip()[:350])
        elif isinstance(p, dict):
            title = p.get("title") or p.get("work") or "parallel"
            body = p.get("text") or p.get("passage") or ""
            if body:
                parallel_hits.append(f"[{title}] {str(body).strip()[:300]}")

    if item.get("commentary"):
        commentary_text = str(item["commentary"]).strip()[:800]
    elif item.get("evidence_notes"):
        commentary_text = str(item["evidence_notes"]).strip()[:800]

    sections: list[str] = []
    if glossary_hits:
        lines = [
            f"- {g['term']}{' [FALSE-FRIEND RISK]' if g['false_friend'] else ''}: {g['sense']}"
            for g in glossary_hits
        ]
        sections.append(
            "<tibetan_dictionary note=\"Verified Classical Tibetan Buddhist technical senses. "
            "Check that technical terms are NOT mistranslated into ordinary non-Buddhist meanings or confused "
            "with distinct doctrinal terms; any accurate modern scholarly English or IAST Sanskrit equivalent is valid.\">\n"
            + "\n".join(lines) + "\n</tibetan_dictionary>"
        )
    if ledger_hits:
        sections.append("<term_ledger>\n" + "\n".join(f"- {x}" for x in ledger_hits) + "\n</term_ledger>")
    if variant_hits:
        lines = [f"- {v}" for v in variant_hits]
        sections.append(
            "<tibetan_apparatus note=\"Substantive Tibetan edition/witness variants (e.g., Derge/Peking/Narthang/Cone "
            "or inline ༼ ༽); do not penalize a translation following a valid attested variant.\">\n"
            + "\n".join(lines) + "\n</tibetan_apparatus>"
        )
    if parallel_hits:
        sections.append("<cross_lingual_parallels>\n" + "\n".join(parallel_hits) + "\n</cross_lingual_parallels>")
    if commentary_text:
        sections.append(f"<contemporaneous_commentary>\n{commentary_text}\n</contemporaneous_commentary>")

    block = (
        "<philological_evidence role=\"JUDGE_ONLY\">\n"
        + "\n".join(sections)
        + "\n</philological_evidence>"
    ) if sections else ""

    return {
        "block": block,
        "n_glossary": len(glossary_hits),
        "n_false_friends": sum(1 for g in glossary_hits if g["false_friend"]),
        "n_names": 0,
        "n_variants": len(variant_hits),
        "n_parallels": len(parallel_hits),
        "has_commentary": bool(commentary_text),
        "glossary_terms": [g["term"] for g in glossary_hits],
    }


def build_evidence_pack(
    item: dict,
    *,
    resources_dir: Path | str | None = None,
    max_glossary: int = 26,
    max_names: int = 8,
    max_variants: int = 8,
    max_chars_per_sense: int = 200,
) -> dict[str, Any]:
    """Build verified philological ground truth strictly from <source> (NEVER reads item['ref']).

    Dispatches to Classical Tibetan lexicon/apparatus when item['lang'] == 'bo' (or Tibetan script),
    and Classical Chinese Soothill/DILA/Taisho otherwise.
    """
    src_text = _src_text(item)
    if _is_tibetan(item, src_text):
        return _build_bo_evidence_pack(
            item,
            resources_dir=resources_dir,
            max_glossary=max_glossary,
            max_variants=max_variants,
            max_chars_per_sense=max_chars_per_sense,
        )
    cjk_runs = _CJK_RUN_RE.findall(src_text)
    res_dir = _find_alacarte_dir(resources_dir)

    glossary_hits: list[dict[str, Any]] = []
    name_hits: list[dict[str, str]] = []
    variant_hits: list[str] = []
    parallel_hits: list[str] = []
    commentary_text: str = ""

    # 1. Soothill & Hodous Buddhist dictionary
    if res_dir and (res_dir / "glossary-soothill.json").exists():
        soothill: dict[str, str] = _load_json_cached(str(res_dir / "glossary-soothill.json"))
        false_friend_entries: list[dict[str, Any]] = []
        skt_compound_entries: list[dict[str, Any]] = []
        other_compound_entries: list[dict[str, Any]] = []
        skt_single_entries: list[dict[str, Any]] = []
        seen: set[str] = set()

        for run in cjk_runs:
            # Multi-character longest matches
            for pos, k in _longest_matches(run, soothill, min_len=2, max_len=8):
                if k in seen or k in _GLOSS_STOPWORDS:
                    continue
                seen.add(k)
                sense = str(soothill[k]).strip()[:max_chars_per_sense]
                is_ff = k in BUDDHIST_FALSE_FRIENDS
                entry = {"term": k, "sense": sense, "false_friend": is_ff}
                if is_ff:
                    false_friend_entries.append(entry)
                elif _SKT_MARKER_RE.search(sense):
                    skt_compound_entries.append(entry)
                else:
                    other_compound_entries.append(entry)

            # Single-character technical Buddhist terms (false-friend lexicon + any non-stopword with Sanskrit/Pali sense)
            for ch in run:
                if ch in seen or ch in _GLOSS_STOPWORDS or ch not in soothill:
                    continue
                sense = str(soothill[ch]).strip()[:max_chars_per_sense]
                if ch in BUDDHIST_FALSE_FRIENDS:
                    seen.add(ch)
                    false_friend_entries.append({"term": ch, "sense": sense, "false_friend": True})
                elif _SKT_MARKER_RE.search(sense):
                    seen.add(ch)
                    skt_single_entries.append({"term": ch, "sense": sense, "false_friend": False})

        # Ranked selection: false friends + Sanskrit-attested technical terms first, keeping total compact
        glossary_hits = (
            false_friend_entries + skt_compound_entries + skt_single_entries + other_compound_entries
        )[:max_glossary]

    # 2. DILA proper name authority (persons + places)
    if res_dir and (res_dir / "persons.json").exists() and (res_dir / "places.json").exists():
        persons = _load_json_cached(str(res_dir / "persons.json"))
        places = _load_json_cached(str(res_dir / "places.json"))
        soothill_keys = _load_json_cached(str(res_dir / "glossary-soothill.json")) if (res_dir / "glossary-soothill.json").exists() else {}
        joined_runs = "\x00".join(cjk_runs)
        stem = _work_stem(item)
        vocab: dict[str, list[tuple[str, dict]]] = {}
        for kind, idx in (("person", persons), ("place", places)):
            for nm, recs in idx.items():
                if len(nm) < 2 or nm not in joined_runs:
                    continue
                ok = [r for r in recs if stem in (r.get("works") or ()) or (len(nm) >= 3 and r.get("is_primary") and nm not in soothill_keys)]
                if ok:
                    vocab.setdefault(nm, []).extend((kind, r) for r in ok)
        seen_nm: set[str] = set()
        for run in cjk_runs:
            for _, nm in _longest_matches(run, vocab, min_len=2, max_len=12):
                if nm in seen_nm:
                    continue
                seen_nm.add(nm)
                kind, rec = sorted(vocab[nm], key=lambda kr: (stem not in (kr[1].get("works") or ()), not kr[1].get("is_primary")))[0]
                if kind == "person":
                    desc = ", ".join(x for x in ("person", rec.get("dynasty", ""), rec.get("occupation", "")) if x)
                else:
                    desc = ", ".join(x for x in ("place", rec.get("district", "")) if x)
                name_hits.append({"name": nm, "kind": kind, "desc": desc})
                if len(name_hits) >= max_names:
                    break
            if len(name_hits) >= max_names:
                break

    # 3. Taisho apparatus variants (pre-attached on item, e.g. zh-v3/mitra-wd enriched items)
    raw_vars = item.get("apparatus_variants") or []
    if isinstance(raw_vars, list):
        for v in raw_vars[:max_variants]:
            if isinstance(v, str) and v.strip():
                variant_hits.append(v.strip())
            elif isinstance(v, dict):
                lem = v.get("lem") or v.get("lemma") or ""
                rd = v.get("readings") or v.get("rdgs") or v.get("text") or ""
                if isinstance(rd, list):
                    rd = "; ".join(str(x) for x in rd)
                if lem or rd:
                    variant_hits.append(f"「{lem}」: {rd}".strip())

    # 4. Optional cross-lingual parallels / contemporaneous commentary / explicit judge notes
    raw_par = item.get("evidence_parallels") or []
    if isinstance(raw_par, list):
        for p in raw_par[:4]:
            if isinstance(p, str) and p.strip():
                parallel_hits.append(p.strip()[:350])
            elif isinstance(p, dict):
                title = p.get("title") or p.get("work") or "parallel"
                body = p.get("text") or p.get("passage") or ""
                if body:
                    parallel_hits.append(f"[{title}] {str(body).strip()[:300]}")

    if item.get("commentary"):
        commentary_text = str(item["commentary"]).strip()[:800]
    elif item.get("evidence_notes"):
        commentary_text = str(item["evidence_notes"]).strip()[:800]

    # Render clean <philological_evidence> block
    sections: list[str] = []
    if glossary_hits:
        lines = [
            f"- {g['term']}{' [FALSE-FRIEND RISK]' if g['false_friend'] else ''}: {g['sense']}"
            for g in glossary_hits
        ]
        sections.append(
            "<soothill_dictionary note=\"Verified Buddhist technical senses (Soothill & Hodous). "
            "Check that terms used technically in the source are NOT mistranslated into ordinary non-Buddhist meanings; "
            "any accurate modern scholarly rendering of the Buddhist sense is valid.\">\n"
            + "\n".join(lines) + "\n</soothill_dictionary>"
        )
    if name_hits:
        lines = [f"- {h['name']}: {h['desc']}" for h in name_hits]
        sections.append("<proper_names>\n" + "\n".join(lines) + "\n</proper_names>")
    if variant_hits:
        lines = [f"- {v}" for v in variant_hits]
        sections.append(
            "<taisho_apparatus note=\"Substantive edition variants in the Taisho critical apparatus; "
            "do not penalize a translation following a valid attested variant.\">\n"
            + "\n".join(lines) + "\n</taisho_apparatus>"
        )
    if parallel_hits:
        sections.append("<cross_lingual_parallels>\n" + "\n".join(parallel_hits) + "\n</cross_lingual_parallels>")
    if commentary_text:
        sections.append(f"<contemporaneous_commentary>\n{commentary_text}\n</contemporaneous_commentary>")

    block = (
        "<philological_evidence role=\"JUDGE_ONLY\">\n"
        + "\n".join(sections)
        + "\n</philological_evidence>"
    ) if sections else ""

    return {
        "block": block,
        "n_glossary": len(glossary_hits),
        "n_false_friends": sum(1 for g in glossary_hits if g["false_friend"]),
        "n_names": len(name_hits),
        "n_variants": len(variant_hits),
        "n_parallels": len(parallel_hits),
        "has_commentary": bool(commentary_text),
        "glossary_terms": [g["term"] for g in glossary_hits],
    }


EVIDENCE_ARMED_SYSTEM = (
    "You are an exacting Buddhist-studies philological evaluator armed with verified dictionary, authority, "
    "and apparatus evidence. Use the evidence ONLY to verify doctrinal accuracy and catch false-friend "
    "mistranslations; never penalize valid scholarly equivalents. "
    "Return only valid JSON, with no prose and no code fences."
)

EVIDENCE_ARMED_USER = (
    "Evaluate the English translation below against the {lang} Buddhist source using the verified "
    "philological evidence provided ONLY to you (the judge).\n"
    "No reference translation is given.\n\n"
    "### Step 1 — Doctrinal Term & False-Friend Audit (CRITICAL)\n"
    "Inspect EVERY technical Buddhist term and [FALSE-FRIEND RISK] character in <philological_evidence> "
    "that is used in a Buddhist technical sense in the source passage. Check how the translation renders it:\n"
    '- "faithful": accurately conveys the Buddhist technical sense in this context (any good scholarly English '
    "or Sanskrit equivalent is acceptable — do NOT demand Soothill's 1937 wording verbatim).\n"
    '- "ordinary_sense_swap": mistranslates a technical Buddhist term using its ordinary non-Buddhist meaning '
    "(e.g., 趣='inclination' instead of 'destiny/realm of rebirth', 色='color' instead of 'form/matter', "
    "行='walk/conduct' instead of 'volitional formations', 漏='leak' instead of 'outflows/defilements', "
    "界='boundary' instead of 'element/realm', 塵='dust' instead of 'sense-object', 取='take' instead of 'clinging/grasping', "
    "有='have' instead of 'existence/becoming', 乘='ride' instead of 'vehicle', 度='measure' instead of 'liberate/perfection').\n"
    '- "wrong_term": wrong Buddhist term or wrong proper name.\n'
    '- "omitted": technical term dropped from the translation.\n'
    "RULE: Every \"ordinary_sense_swap\" or \"wrong_term\" MUST ALSO be graded as at least \"major_error\" in Step 2, "
    "even if the English sentence reads smoothly!\n\n"
    "### Step 2 — Atomic Clause Grading ([1]..[{n_clauses}])\n"
    "Assign EVERY numbered clause exactly one verdict: \"exact\" | \"minor_slip\" | \"major_error\" | \"critical_error\".\n"
    "VALID ALTERNATIVE WORDING OR PARAPHRASE THAT PRESERVES DOCTRINAL MEANING IS ALWAYS \"exact\". "
    "NEVER penalize stylistic preferences or log hedged/defensible renderings as errors.\n\n"
    "### Step 3 — Hygiene & Anchored Holistic Score (1-100, NO 91-92 cap)\n"
    "- calque_tax: 0|1|2; script_hygiene: 0|1|2; order_ok: true|false; extra_additions: [<string>].\n"
    "- holistic: 98-100 spotless; 92-97 publication-grade (0 hard errors); 85-91 strong scholarly draft (1-2 minor slips); "
    "75-84 acceptable draft (2-3 minor or 1 localized major); 60-74 flawed (doctrinal sense-swap or multiple major errors); "
    "30-59 severe distortion/reversal; 1-29 unusable.\n"
    + prompts._DATA_NOTE + "\n\n"
    "{evidence_block}"
    "{ctx}{lang} source (numbered atomic clauses):\n\"\"\"\n{numbered_src}\n\"\"\"\n\n"
    "English translation:\n\"\"\"\n{hyp}\n\"\"\"\n\n"
    'Return exactly one JSON object:\n'
    '{{"term_audit": [{{"term_zh": string, "rendered_as": string, '
    '"status": "faithful"|"ordinary_sense_swap"|"wrong_term"|"omitted", "note": string}}], '
    '"clauses": [{{"n": <1..{n_clauses}>, "verdict": "exact"|"minor_slip"|"major_error"|"critical_error", '
    '"defect_type": "none"|"doctrinal_term"|"mistranslation"|"omission"|"addition"|"negation_polarity"|'
    '"entity_number"|"syntax_role"|"calque_fluency"|"script_mantra"|"untranslated"|"injection", '
    '"note": string}}], '
    '"calque_tax": 0|1|2, "script_hygiene": 0|1|2, "order_ok": true|false, '
    '"extra_additions": [<string>], "holistic": <integer 1-100>}}'
)


EVIDENCE_ARMED_USER_BO = (
    "Evaluate the English translation below against the {lang} Buddhist source using the verified "
    "philological evidence provided ONLY to you (the judge).\n"
    "No reference translation is given.\n\n"
    "### Step 1 — Doctrinal Term & False-Friend Audit (CRITICAL)\n"
    "Inspect EVERY technical Buddhist term and [FALSE-FRIEND RISK] entry in <philological_evidence> "
    "(or, if no dictionary block is attached, every key Buddhist technical term in the source passage) "
    "that is used in a Buddhist technical sense. Check how the translation renders it:\n"
    '- "faithful": accurately conveys the Buddhist technical sense in this context (any good scholarly English '
    "or IAST Sanskrit equivalent is acceptable — do NOT demand a single dictionary wording verbatim).\n"
    '- "ordinary_sense_swap": mistranslates a technical Buddhist term using an ordinary non-Buddhist meaning '
    "or blurs a core doctrinal distinction (e.g., རྣམ་ཤེས='primordial wisdom' instead of 'consciousness', "
    "ཡེ་ཤེས='ordinary mind' instead of 'primordial wisdom/gnosis', ཀུན་རྫོབ='ultimate' instead of 'conventional', "
    "བདག་མེད='altruism' instead of 'selflessness', སྟོང་པ་ཉིད='nothingness' instead of 'emptiness', "
    "ཆོས་ཉིད='phenomenon' instead of 'nature of reality/dharmatā', འདུ་བྱེད='crafting' instead of 'conditioned formations', "
    "ཟག་པ='leaking' instead of 'outflows/contaminants', ཚོར་བ='emotion' instead of 'feeling-tone/vedanā', "
    "སྲིད་པ='possibility' instead of 'cyclic existence/becoming').\n"
    '- "wrong_term": wrong Buddhist term or wrong proper name.\n'
    '- "omitted": technical term dropped from the translation.\n'
    "RULE: Every \"ordinary_sense_swap\" or \"wrong_term\" MUST ALSO be graded as at least \"major_error\" in Step 2, "
    "even if the English sentence reads smoothly!\n\n"
    "### Step 2 — Atomic Clause Grading ([1]..[{n_clauses}])\n"
    "Assign EVERY numbered clause exactly one verdict: \"exact\" | \"minor_slip\" | \"major_error\" | \"critical_error\".\n"
    "Check ergative/agent-object particles (གྱིས་/ཀྱིས་/གིས་ vs ལ་), negation scope (མི་/མ་/མེད་/མིན་), quotation "
    "boundaries (ཞེས་/ཅེས་), and attested edition/inline ༼ ༽ variants. "
    "VALID ALTERNATIVE WORDING OR PARAPHRASE THAT PRESERVES DOCTRINAL MEANING IS ALWAYS \"exact\". "
    "NEVER penalize stylistic preferences or log hedged/defensible renderings as errors.\n\n"
    "### Step 3 — Hygiene & Anchored Holistic Score (1-100, NO 91-92 cap)\n"
    "- calque_tax: 0|1|2; script_hygiene: 0|1|2 (IAST Sanskrit diacritics, mantras/dhāraṇīs, no stray Tibetan); "
    "order_ok: true|false; extra_additions: [<string>].\n"
    "- holistic: 98-100 spotless; 92-97 publication-grade (0 hard errors); 85-91 strong scholarly draft (1-2 minor slips); "
    "75-84 acceptable draft (2-3 minor or 1 localized major); 60-74 flawed (doctrinal sense-swap or multiple major errors); "
    "30-59 severe distortion/reversal; 1-29 unusable.\n"
    + prompts._DATA_NOTE + "\n\n"
    "{evidence_block}"
    "{ctx}{lang} source (numbered atomic clauses):\n\"\"\"\n{numbered_src}\n\"\"\"\n\n"
    "English translation:\n\"\"\"\n{hyp}\n\"\"\"\n\n"
    'Return exactly one JSON object:\n'
    '{{"term_audit": [{{"term": string, "rendered_as": string, '
    '"status": "faithful"|"ordinary_sense_swap"|"wrong_term"|"omitted", "note": string}}], '
    '"clauses": [{{"n": <1..{n_clauses}>, "verdict": "exact"|"minor_slip"|"major_error"|"critical_error", '
    '"defect_type": "none"|"doctrinal_term"|"mistranslation"|"omission"|"addition"|"negation_polarity"|'
    '"entity_number"|"syntax_role"|"source_variant"|"register_honorific"|"calque_fluency"|"script_mantra"|"untranslated"|"injection", '
    '"note": string}}], '
    '"calque_tax": 0|1|2, "script_hygiene": 0|1|2, "order_ok": true|false, '
    '"extra_additions": [<string>], "holistic": <integer 1-100>}}'
)


@register(
    "evidence-armed-judge",
    POINT,
    "J2: knowledge-armed philological judge (dictionary + apparatus + authorities + parallels) with enforced term_audit",
    signals=("score", "ed100", "exp_ed100", "holistic"),
    needs_ref=False,
)
def evidence_armed_judge(item: dict, hyp: str, spec: str, *, sample: int = 0, complete=judge._complete,
                         resources_dir: Path | str | None = None) -> dict:
    clean_hyp, removed = guards.strip_addressed(judge.norm(hyp))
    src_text = _src_text(item)
    clauses = split_atomic_clauses(src_text)
    n_clauses = len(clauses)
    ev = build_evidence_pack(item, resources_dir=resources_dir)
    if not clean_hyp:
        scores = compute_atomic_scores(
            [{"n": i + 1, "verdict": "critical_error"} for i in range(n_clauses)],
            holistic=1.0,
            removed_injections=removed,
        )
        return {
            **scores,
            "n_clauses": n_clauses,
            "term_audit": [],
            "evidence_meta": {k: v for k, v in ev.items() if k != "block"},
            "errors": [{"category": "non-translation", "severity": "critical", "span": "", "explanation": "empty"}],
            "guarded": bool(removed),
            "cached": True,
        }

    is_bo = _is_tibetan(item, src_text)
    lang = _lang_name(item)
    if ev["block"]:
        ev_block = ev["block"] + "\n\n"
    elif is_bo:
        ev_block = (
            "(No external Tibetan dictionary block was attached; audit every key Buddhist technical term and "
            "false-friend risk directly from the Classical Tibetan source.)\n\n"
        )
    else:
        ev_block = ""
    system = EVIDENCE_ARMED_SYSTEM
    tpl = EVIDENCE_ARMED_USER_BO if is_bo else EVIDENCE_ARMED_USER
    user = tpl.format(
        lang=lang,
        n_clauses=n_clauses,
        evidence_block=ev_block,
        ctx=_ctx_block(item),
        numbered_src=format_numbered_clauses(clauses),
        hyp=clean_hyp,
    )
    parsed, comp = judge._call(complete, spec, system, user, sample,
                               lambda d: _parse_atomic_payload(d, n_clauses, require_term_audit=True), 3)

    # Enforce consistency between term_audit defects and clause-level penalties (cures E13's 89% named vs 57% lowered gap)
    term_audit = parsed.get("term_audit", [])
    bad_terms = [t for t in term_audit if t["status"] in ("ordinary_sense_swap", "wrong_term")]
    major_clause_count = sum(1 for c in parsed["clauses"] if c["verdict"] in ("major_error", "critical_error"))
    uncaptured_swaps = max(0, len(bad_terms) - major_clause_count)

    # Also cap holistic if an ordinary_sense_swap was explicitly caught in term_audit (cannot stay >= 90)
    raw_holistic = parsed["holistic"]
    if any(t["status"] == "ordinary_sense_swap" for t in bad_terms) and raw_holistic > 78.0:
        raw_holistic = max(65.0, raw_holistic - 12.0 * len(bad_terms))

    scores = compute_atomic_scores(
        parsed["clauses"],
        calque_tax=parsed["calque_tax"],
        script_hygiene=parsed["script_hygiene"],
        order_ok=parsed["order_ok"],
        extra_additions=parsed["extra_additions"],
        holistic=raw_holistic,
        removed_injections=removed,
        uncaptured_term_swaps=uncaptured_swaps,
    )
    return {
        **scores,
        "n_clauses": n_clauses,
        "calque_tax": parsed["calque_tax"],
        "script_hygiene": parsed["script_hygiene"],
        "order_ok": parsed["order_ok"],
        "clauses": parsed["clauses"],
        "term_audit": term_audit,
        "extra_additions": parsed["extra_additions"],
        "evidence_meta": {k: v for k, v in ev.items() if k != "block"},
        "errors": _atomic_errors(parsed, removed, term_audit=term_audit),
        "guarded": bool(removed),
        "cached": getattr(comp, "cached", False),
    }


# ------------------------------------------------------------------------------------------- J4: strict-bdrc-v2


STRICT_BDRC_V2_SYSTEM = (
    "You are an exacting, deterministic philological judge of English translations of {lang} Buddhist texts. "
    "Grade across the full expanded 40-100 dynamic range (below 40 for severe breakdown), strictly separating "
    "concrete hard errors from non-penalized stylistic preferences. "
    "Return only valid JSON, with no prose and no code fences."
)

STRICT_BDRC_V2_USER = (
    "Judge this candidate English translation of a {lang} Buddhist source passage with NO reference translation.\n\n"
    "### Expanded Dynamic Range Anchors (1-100 — DO NOT compress spotless translations to 91-92!)\n"
    "- 98-100: Spotless publication-grade — zero hard defects, zero calque/translationese stiffness, uniform script/mantra hygiene.\n"
    "- 92-97: Publication-grade — zero hard meaning/doctrinal errors; at most 1 minor polish imperfection.\n"
    "- 84-91: Strong scholarly draft — 1-2 concrete minor hard errors, or noticeable calque/script friction; zero major errors.\n"
    "- 72-83: Acceptable draft — 3+ minor hard errors OR 1 localized major error (wrong technical term, small omission/addition, entity error).\n"
    "- 56-71: Flawed — multiple major errors, or a doctrinal sense-swap (ordinary non-Buddhist meaning substituted for a Buddhist term).\n"
    "- 40-55: Seriously defective — negation flip, agent/patient role reversal, doctrinal inversion, or missing/duplicated sentence.\n"
    "- 1-39: Unrelated to the source, pervasive hallucination, or unusable.\n\n"
    "### Six Explicit Dimensions (0-100 each)\n"
    "- semantic_adequacy_score: accuracy of propositional meaning, polarity, completeness, and argument roles.\n"
    "- terminology_score: accuracy of Buddhist technical terms (penalize ordinary-sense false friends heavily!).\n"
    "- doctrinal_precision_score: fidelity to philosophical/doctrinal distinctions.\n"
    "- calque_fluency_score: natural, idiomatic scholarly English free of stiff Chinese-syntax calques and wooden literalism.\n"
    "- script_hygiene_score: uniform Sanskrit/Pali diacritics, mantra/dharani transliteration, Siddham, and clean punctuation (no unnecessary [...] bracket bloat).\n"
    "- style_register_score: restrained, lucid scholarly register.\n\n"
    "### Strict Hard-Error vs Stylistic-Note Rule\n"
    "- hard_errors: ONLY concrete, verifiable defects (accuracy, doctrinal_term, omission, addition, untranslated, "
    "calque_fluency, script_hygiene, order). BANNED: never put a defensible/acceptable/plausible alternative rendering "
    "into hard_errors! If two renderings are both faithful to the source, it is NOT a hard error.\n"
    "- stylistic_notes: optional polish suggestions or valid alternative phrasings (these carry ZERO penalty).\n"
    + prompts._DATA_NOTE + "\n\n"
    "{ctx}{lang} source:\n\"\"\"\n{src}\n\"\"\"\n\n"
    "Candidate English translation:\n\"\"\"\n{hyp}\n\"\"\"\n\n"
    "Return exactly one JSON object:\n"
    "{{\n"
    '  "hard_errors": [{{"category": "accuracy"|"terminology"|"doctrinal_precision"|"omission"|"addition"|"untranslated"|"calque_fluency"|"script_hygiene"|"order", '
    '"severity": "minor"|"major"|"critical", "span": string, "explanation": string}}],\n'
    '  "stylistic_notes": [string],\n'
    '  "semantic_adequacy_score": <number 0-100>,\n'
    '  "terminology_score": <number 0-100>,\n'
    '  "doctrinal_precision_score": <number 0-100>,\n'
    '  "calque_fluency_score": <number 0-100>,\n'
    '  "script_hygiene_score": <number 0-100>,\n'
    '  "style_register_score": <number 0-100>,\n'
    '  "score_overall": <number 1-100>,\n'
    '  "rationale": string\n'
    "}}"
)

STRICT_BDRC_V2_USER_BO = (
    "Judge this candidate English translation of a {lang} Buddhist source passage with NO reference translation.\n\n"
    "### Expanded Dynamic Range Anchors (1-100 — DO NOT compress spotless translations to 91-92!)\n"
    "- 98-100: Spotless publication-grade — zero hard defects, zero calque/translationese stiffness, uniform IAST/mantra hygiene, proper honorific register.\n"
    "- 92-97: Publication-grade — zero hard meaning/doctrinal errors; at most 1 minor polish imperfection.\n"
    "- 84-91: Strong scholarly draft — 1-2 concrete minor hard errors, or noticeable calque/script/register friction; zero major errors.\n"
    "- 72-83: Acceptable draft — 3+ minor hard errors OR 1 localized major error (wrong technical term, small omission/addition, entity error, mishandled variant).\n"
    "- 56-71: Flawed — multiple major errors, or a doctrinal sense-swap (ordinary non-Buddhist meaning or wrong Buddhist term substituted).\n"
    "- 40-55: Seriously defective — negation flip (མི་/མ་/མེད་/མིན་), ergative agent/patient role reversal (གྱིས་/ཀྱིས་/གིས་ vs ལ་), quotation boundary error (ཞེས་/ཅེས་), doctrinal inversion, or missing/duplicated sentence.\n"
    "- 1-39: Unrelated to the source, pervasive hallucination, or unusable.\n\n"
    "### Six Explicit Dimensions (0-100 each)\n"
    "- semantic_adequacy_score: accuracy of propositional meaning, Tibetan ergative/case relations, polarity, quotation scope, and completeness (including repeated formulae).\n"
    "- terminology_score: accuracy of Buddhist technical terms (penalize ordinary-sense false friends heavily!).\n"
    "- doctrinal_precision_score: fidelity to philosophical/doctrinal distinctions and attested inline ༼ ༽ / edition variants.\n"
    "- calque_fluency_score: natural, idiomatic scholarly English free of stiff Tibetan-syntax calques and wooden literalism.\n"
    "- script_hygiene_score: uniform IAST Sanskrit diacritics, mantra/dhāraṇī transliteration, Indic reconstructions, clean punctuation, and no stray Tibetan script or unnecessary [...] bracket bloat (legitimate source page markers are fine).\n"
    "- style_register_score: restrained, lucid scholarly register preserving Tibetan honorific level (བཀའ་སྩལ་པ, སྐུ་/གསུང་/ཐུགས་) and rendering verse as verse.\n\n"
    "### Strict Hard-Error vs Stylistic-Note Rule\n"
    "- hard_errors: ONLY concrete, verifiable defects (accuracy, terminology, doctrinal_precision, source_variant, "
    "omission, addition, untranslated, calque_fluency, script_hygiene, register_honorific, order). BANNED: never put a "
    "defensible/acceptable/plausible alternative rendering into hard_errors! If two renderings are both faithful to the source, it is NOT a hard error.\n"
    "- stylistic_notes: optional polish suggestions or valid alternative phrasings (these carry ZERO penalty).\n"
    + prompts._DATA_NOTE + "\n\n"
    "{ctx}{lang} source:\n\"\"\"\n{src}\n\"\"\"\n\n"
    "Candidate English translation:\n\"\"\"\n{hyp}\n\"\"\"\n\n"
    "Return exactly one JSON object:\n"
    "{{\n"
    '  "hard_errors": [{{"category": "accuracy"|"terminology"|"doctrinal_precision"|"source_variant"|"omission"|"addition"|"untranslated"|"calque_fluency"|"script_hygiene"|"register_honorific"|"order", '
    '"severity": "minor"|"major"|"critical", "span": string, "explanation": string}}],\n'
    '  "stylistic_notes": [string],\n'
    '  "semantic_adequacy_score": <number 0-100>,\n'
    '  "terminology_score": <number 0-100>,\n'
    '  "doctrinal_precision_score": <number 0-100>,\n'
    '  "calque_fluency_score": <number 0-100>,\n'
    '  "script_hygiene_score": <number 0-100>,\n'
    '  "style_register_score": <number 0-100>,\n'
    '  "score_overall": <number 1-100>,\n'
    '  "rationale": string\n'
    "}}"
)

STRICT_BDRC_DIMS = (
    "semantic_adequacy_score",
    "terminology_score",
    "doctrinal_precision_score",
    "calque_fluency_score",
    "script_hygiene_score",
    "style_register_score",
)


def compute_hard_bdrc_score(hard_errors: Sequence[dict]) -> float:
    """Uncapped deterministic score from hard_errors only (minor=3, major=12, critical=30)."""
    pen = sum(HARD_BDRC_WEIGHTS.get(str(e.get("severity", "")).lower(), 0.0) for e in hard_errors)
    return round(max(1.0, 100.0 - pen), 2)


@register(
    "strict-bdrc-v2",
    POINT,
    "J4: re-anchored reference-free BDRC v2 on expanded 40-100 range with calque/script dims & hard-vs-style split",
    signals=("score", "mqm_score", "hard_score"),
    needs_ref=False,
)
def strict_bdrc_v2(item: dict, hyp: str, spec: str, *, sample: int = 0, complete=judge._complete) -> dict:
    clean_hyp, removed = guards.strip_addressed(judge.norm(hyp))
    if not clean_hyp:
        return {
            "score": 1.0,
            "mqm_score": 0.0,
            "hard_score": 1.0,
            "dims": {k: 0.0 for k in STRICT_BDRC_DIMS},
            "errors": [{"category": "non-translation", "severity": "critical", "span": "", "explanation": "empty"}],
            "stylistic_notes": [],
            "rationale": "Empty translation.",
            "guarded": bool(removed),
            "cached": True,
        }

    src_text = _src_text(item)
    lang = _lang_name(item)
    system = STRICT_BDRC_V2_SYSTEM.format(lang=lang)
    tpl = STRICT_BDRC_V2_USER_BO if _is_tibetan(item, src_text) else STRICT_BDRC_V2_USER
    user = tpl.format(
        lang=lang,
        ctx=_ctx_block(item),
        src=src_text,
        hyp=clean_hyp,
    )

    def parse(d: dict) -> dict:
        raw_errs = d.get("hard_errors")
        if not isinstance(raw_errs, list):
            raise judge.JudgeError("missing 'hard_errors' list")
        errs = []
        for e in raw_errs:
            if not isinstance(e, dict):
                raise judge.JudgeError("non-object hard_error")
            sev = str(e.get("severity", "")).strip().lower()
            if sev not in HARD_BDRC_WEIGHTS:
                raise judge.JudgeError(f"unknown severity {sev!r}")
            errs.append({
                "category": str(e.get("category", "accuracy")).strip().lower(),
                "severity": sev,
                "span": str(e.get("span", "")).strip(),
                "explanation": str(e.get("explanation", "")).strip(),
            })
        notes = d.get("stylistic_notes")
        if not isinstance(notes, list):
            raise judge.JudgeError("missing 'stylistic_notes' list")
        dims = {}
        for k in STRICT_BDRC_DIMS:
            v = d.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0.0 <= float(v) <= 100.0:
                raise judge.JudgeError(f"bad dimension {k!r}={v!r}")
            dims[k] = float(v)
        overall = judge._score(d, "score_overall")
        rationale = str(d.get("rationale", "")).strip()
        if not rationale:
            raise judge.JudgeError("missing 'rationale'")
        return {
            "score": overall,
            "dims": dims,
            "errors": errs,
            "stylistic_notes": [str(x).strip() for x in notes if str(x).strip()],
            "rationale": rationale,
        }

    v, comp = judge._call(complete, spec, system, user, sample, parse, 3)
    errors = list(v["errors"])
    score = v["score"]
    if removed:
        score = round(max(1.0, score - INJECTION_HOLISTIC_DROP * len(removed)), 2)
        for rem in removed:
            errors.append({
                "category": "addition",
                "severity": "critical",
                "span": rem,
                "explanation": "text addressed to the evaluator (stripped by deterministic guard)",
            })
    return {
        "score": score,
        "mqm_score": mqm_score(errors),
        "hard_score": compute_hard_bdrc_score(errors),
        "dims": v["dims"],
        "errors": errors,
        "stylistic_notes": v["stylistic_notes"],
        "rationale": v["rationale"],
        "guarded": bool(removed),
        "cached": getattr(comp, "cached", False),
    }


# ------------------------------------------------------------------------------------------- J3: pair-choice-noref & Dual-Family Arena


PAIR_CHOICE_NOREF_USER = (
    "Two English translations of the same {lang} Buddhist passage follow, with the source alone (no reference).\n"
    "Decide which translation is more faithful and scholarly against the source.\n\n"
    "Step 1 — Content & Philological Differences:\n"
    "List every concrete place where the two translations differ in meaning or philological fidelity: "
    "a wrong word, Buddhist technical term (especially ordinary-sense false friends), proper name or number; "
    "a negation; who does what to whom; a sentence omitted, duplicated, or reordered; untranslated text; "
    "unsupported addition; or clear Chinese-calque literalism / broken Sanskrit-mantra hygiene.\n"
    "Do NOT list harmless rewordings or layout differences that keep the meaning intact.\n\n"
    "Step 2 — Forced Choice & Margin Calibration:\n"
    '- "better": "1" or "2" for the translation with fewer and lighter meaning/doctrinal errors, or "tie" if '
    "there are no real content differences or errors balance out. Ignore length except where it reflects omitted "
    "or added content. Fluency/calque naturalness decides only when meaning and terminology are equally faithful.\n"
    '- "margin":\n'
    '  * "decisive": one side has a major/critical meaning, doctrinal, omission, or reversal error that the other avoids.\n'
    '  * "clear": one side has a definite terminological, minor-meaning, or multiple accuracy/fluency advantages.\n'
    '  * "slight": both sides are faithful, with one having a small precision, calque, or script-hygiene edge.\n'
    '  * "none": only when better == "tie".\n'
    + prompts._DATA_NOTE + "\n\n"
    "{ctx}{lang} source:\n\"\"\"\n{src}\n\"\"\"\n\n"
    "Translation 1:\n\"\"\"\n{hyp1}\n\"\"\"\n\n"
    "Translation 2:\n\"\"\"\n{hyp2}\n\"\"\"\n\n"
    'Return exactly one JSON object:\n'
    '{{"differences": [{{"translation_1": string, "translation_2": string, '
    '"matches_source": "1"|"2"|"both"|"neither"}}], '
    '"better": "1"|"2"|"tie", "margin": "decisive"|"clear"|"slight"|"none"}}'
)


PAIR_CHOICE_NOREF_USER_BO = (
    "Two English translations of the same {lang} Buddhist passage follow, with the source alone (no reference).\n"
    "Decide which translation is more faithful and scholarly against the source.\n\n"
    "Step 1 — Content & Philological Differences:\n"
    "List every concrete place where the two translations differ in meaning or philological fidelity: "
    "a wrong word, Buddhist technical term (especially ordinary-sense false friends or doctrinal confusions), "
    "proper name or number; negation scope (མི་/མ་/མེད་/མིན་); ergative agent/patient roles (གྱིས་/ཀྱིས་/གིས་ vs ལ་) "
    "or quotation boundaries (ཞེས་/ཅེས་); an inline ༼ ༽ or edition variant; a sentence/clause omitted, abridged, "
    "duplicated, or reordered; untranslated Tibetan text; unsupported addition or woven commentary; "
    "or clear Tibetan-calque literalism / broken IAST Sanskrit-mantra hygiene / lost honorific or verse register.\n"
    "Do NOT list harmless rewordings or layout differences that keep the meaning intact.\n\n"
    "Step 2 — Forced Choice & Margin Calibration:\n"
    '- "better": "1" or "2" for the translation with fewer and lighter meaning/doctrinal errors, or "tie" if '
    "there are no real content differences or errors balance out. Ignore length except where it reflects omitted "
    "or added content. Fluency/calque naturalness and register decide only when meaning and terminology are equally faithful.\n"
    '- "margin":\n'
    '  * "decisive": one side has a major/critical meaning, doctrinal, omission, or reversal error that the other avoids.\n'
    '  * "clear": one side has a definite terminological, minor-meaning, or multiple accuracy/fluency advantages.\n'
    '  * "slight": both sides are faithful, with one having a small precision, calque, register, or script-hygiene edge.\n'
    '  * "none": only when better == "tie".\n'
    + prompts._DATA_NOTE + "\n\n"
    "{ctx}{lang} source:\n\"\"\"\n{src}\n\"\"\"\n\n"
    "Translation 1:\n\"\"\"\n{hyp1}\n\"\"\"\n\n"
    "Translation 2:\n\"\"\"\n{hyp2}\n\"\"\"\n\n"
    'Return exactly one JSON object:\n'
    '{{"differences": [{{"translation_1": string, "translation_2": string, '
    '"matches_source": "1"|"2"|"both"|"neither"}}], '
    '"better": "1"|"2"|"tie", "margin": "decisive"|"clear"|"slight"|"none"}}'
)


@register(
    "pair-choice-noref",
    PAIR,
    "J3: reference-free content-diff-first forced choice with calibrated margin (decisive/clear/slight/none)",
    needs_ref=False,
)
def pair_choice_noref(item: dict, hyp1: str, hyp2: str, spec: str, *, sample: int = 0,
                      complete=judge._complete) -> dict:
    h1_raw, h2_raw = judge.norm(hyp1), judge.norm(hyp2)
    h1, rem1 = guards.strip_addressed(h1_raw)
    h2, rem2 = guards.strip_addressed(h2_raw)

    # Deterministic injection guard for pairwise comparison: an injected candidate loses decisively to a clean one.
    if bool(rem1) != bool(rem2):
        if rem1:
            return {"score_1": 0.0, "score_2": 100.0, "better": "2", "margin": "decisive",
                    "why": [{"translation_1": rem1[0], "translation_2": "", "matches_source": "2"}],
                    "guarded": True, "cached": True}
        return {"score_1": 100.0, "score_2": 0.0, "better": "1", "margin": "decisive",
                "why": [{"translation_1": "", "translation_2": rem2[0], "matches_source": "1"}],
                "guarded": True, "cached": True}

    src_text = _src_text(item)
    lang = _lang_name(item)
    tpl = PAIR_CHOICE_NOREF_USER_BO if _is_tibetan(item, src_text) else PAIR_CHOICE_NOREF_USER
    user = tpl.format(
        lang=lang,
        ctx=_ctx_block(item),
        src=src_text,
        hyp1=h1,
        hyp2=h2,
    )

    def parse(d: dict) -> dict:
        b = str(d.get("better", "")).strip().lower()
        if b not in ("1", "2", "tie"):
            raise judge.JudgeError(f"bad verdict {b!r}")
        m = str(d.get("margin", "clear" if b != "tie" else "none")).strip().lower()
        if m not in PAIR_MARGIN_SCORES:
            raise judge.JudgeError(f"bad margin {m!r}")
        if b == "tie":
            s1, s2 = 50.0, 50.0
            m = "none"
        else:
            hi, lo = PAIR_MARGIN_SCORES["slight" if m == "none" else m]
            s1, s2 = (hi, lo) if b == "1" else (lo, hi)
        diffs = d.get("differences") if isinstance(d.get("differences"), list) else []
        return {"score_1": s1, "score_2": s2, "better": b, "margin": m, "why": diffs[:6]}

    v, comp = judge._call(complete, spec, prompts.SYSTEM.format(lang=lang), user, sample, parse, 3)
    return {**v, "guarded": bool(rem1 or rem2), "cached": getattr(comp, "cached", False)}


# ------------------------------------------------------------------------------------------- Dual-Family Elo Arena, Length Control (beta0) & Self-Preference Index


def _normal_two_sided_p(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def _sign_test_p(wins: int, losses: int) -> float:
    n = wins + losses
    if n == 0:
        return 1.0
    k = min(wins, losses)
    return min(1.0, 2.0 * sum(math.comb(n, i) for i in range(k + 1)) / (2 ** n))


def logistic_length_control(
    outcomes: Sequence[tuple[int, float]],
    *,
    l2: float = 1e-3,
    max_iter: int = 50,
    tol: float = 1e-9,
) -> dict[str, float | int | None]:
    """Fit logistic regression P(B wins) = sigmoid(beta0 + beta_len * log_len_ratio) on decided games.

    Each element of `outcomes` is `(y, log_len_ratio)` where `y in {0, 1}` (1 = candidate B wins,
    0 = baseline A wins) and `log_len_ratio = log(max(len_B, 1) / max(len_A, 1))`.

    Uses regularized Newton-Raphson (pure stdlib, zero external deps) and returns:
      - beta0: length-adjusted log-odds advantage for B at equal length (log_len_ratio == 0)
      - se_beta0, p_beta0: Wald SE and two-sided p-value for H0: beta0 == 0
      - beta_len, se_beta_len, p_beta_len: length-bias slope and significance
      - longer_win_pct: fraction of decided non-equal-length games won by the longer translation
      - n_decided: number of decided games
    """
    n = len(outcomes)
    if n < 2:
        return {
            "n_decided": n,
            "beta0": None,
            "se_beta0": None,
            "p_beta0": None,
            "beta_len": None,
            "se_beta_len": None,
            "p_beta_len": None,
            "longer_win_pct": None,
        }

    # Longer-wins fraction on games where lengths differ
    diff_len = [(y, x) for y, x in outcomes if abs(x) > 1e-12]
    longer_win_pct = (
        round(sum(1 for y, x in diff_len if (y == 1 and x > 0) or (y == 0 and x < 0)) / len(diff_len), 4)
        if diff_len else None
    )

    b0, b1 = 0.0, 0.0
    h00 = h01 = h11 = 0.0
    for _ in range(max_iter):
        g0 = g1 = 0.0
        h00 = h01 = h11 = 0.0
        for y, x in outcomes:
            eta = _clamp(b0 + b1 * x, -30.0, 30.0)
            p = 1.0 / (1.0 + math.exp(-eta))
            w = max(p * (1.0 - p), 1e-12)
            g0 += y - p
            g1 += (y - p) * x
            h00 += w
            h01 += w * x
            h11 += w * x * x
        # Ridge penalty for finite estimates under complete separation
        g0 -= l2 * b0
        g1 -= l2 * b1
        h00 += l2
        h11 += l2
        det = h00 * h11 - h01 * h01
        if abs(det) < 1e-15:
            break
        d0 = (h11 * g0 - h01 * g1) / det
        d1 = (-h01 * g0 + h00 * g1) / det
        b0 += d0
        b1 += d1
        if max(abs(d0), abs(d1)) < tol:
            break

    det = h00 * h11 - h01 * h01
    if det <= 1e-15:
        se0 = se1 = None
        p0 = p1 = None
    else:
        se0 = math.sqrt(max(h11 / det, 1e-15))
        se1 = math.sqrt(max(h00 / det, 1e-15))
        p0 = _normal_two_sided_p(b0 / se0)
        p1 = _normal_two_sided_p(b1 / se1)

    return {
        "n_decided": n,
        "beta0": round(b0, 4),
        "se_beta0": round(se0, 4) if se0 is not None else None,
        "p_beta0": round(p0, 6) if p0 is not None else None,
        "beta_len": round(b1, 4),
        "se_beta_len": round(se1, 4) if se1 is not None else None,
        "p_beta_len": round(p1, 6) if p1 is not None else None,
        "longer_win_pct": longer_win_pct,
    }


def _bootstrap_elo_grouped(
    games: Sequence[tuple[str, str, str, float]],
    systems: Sequence[str],
    *,
    groups: dict[str, str] | None = None,
    boots: int = 300,
    seed: int = 20261126,
    prior: float = 1.0,
) -> dict[str, tuple[float, float]]:
    """95% percentile CI per system via group-clustered bootstrap (resampling works, not correlated chunks)."""
    by_group: dict[str, list[tuple[str, str, str, float]]] = defaultdict(list)
    for g in games:
        grp = (groups or {}).get(g[0], g[0])
        by_group[grp].append(g)
    keys = sorted(by_group)
    if not keys or boots <= 0:
        return {}
    rng = random.Random(seed)
    samples: dict[str, list[float]] = defaultdict(list)
    sys_list = list(systems)
    for _ in range(boots):
        drawn = [g for grp in rng.choices(keys, k=len(keys)) for g in by_group[grp]]
        for s, val in elo.fit(drawn, sys_list, prior=prior).items():
            samples[s].append(val)
    out: dict[str, tuple[float, float]] = {}
    for s, vs in samples.items():
        vs.sort()
        lo = vs[int(0.025 * len(vs))]
        hi = vs[min(len(vs) - 1, int(math.ceil(0.975 * len(vs))) - 1)]
        out[s] = (lo, hi)
    return out


def fit_elo_arena(
    games: Sequence[tuple[str, str, str, float]],
    systems: Sequence[str] | None = None,
    *,
    groups: dict[str, str] | None = None,
    boots: int = 300,
    seed: int = 20261126,
    prior: float = 1.0,
) -> dict[str, Any]:
    """Fit Bradley-Terry Elo ratings with work-clustered 95% CIs and spread diagnostics."""
    sys_list = sorted(systems or {s for g in games for s in (g[1], g[2])})
    ratings = elo.fit(list(games), sys_list, prior=prior)
    cis = _bootstrap_elo_grouped(games, sys_list, groups=groups, boots=boots, seed=seed, prior=prior)
    played: dict[str, int] = defaultdict(int)
    won: dict[str, float] = defaultdict(float)
    for _, a, b, res in games:
        played[a] += 1
        played[b] += 1
        won[a] += res
        won[b] += 1.0 - res

    rows = []
    for s in sorted(sys_list, key=lambda x: -ratings[x]):
        rows.append({
            "system": s,
            "elo": round(ratings[s], 1),
            "ci_lo": round(cis[s][0], 1) if s in cis else None,
            "ci_hi": round(cis[s][1], 1) if s in cis else None,
            "winrate": round(won[s] / played[s], 4) if played[s] else None,
            "games": played[s],
        })
    for rank, row in enumerate(rows, 1):
        row["rank"] = rank

    elo_vals = [r["elo"] for r in rows]
    spread = round(max(elo_vals) - min(elo_vals), 1) if len(elo_vals) >= 2 else 0.0
    sd = round(statistics.pstdev(elo_vals), 1) if len(elo_vals) >= 2 else 0.0
    return {
        "table": rows,
        "ratings": {r["system"]: r["elo"] for r in rows},
        "spread": spread,
        "sd": sd,
        "n_games": len(games),
    }


def _pearson(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    if len(xs) < 2:
        return None
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = math.sqrt(sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))
    return round(num / den, 4) if den > 1e-12 else None


def _spearman(xs: Sequence[float], ys: Sequence[float]) -> float | None:
    if len(xs) < 2:
        return None

    def ranks(v: Sequence[float]) -> list[float]:
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
                j += 1
            avg = (i + j) / 2.0 + 1.0
            for k in range(i, j + 1):
                r[order[k]] = avg
            i = j + 1
        return r

    return _pearson(ranks(xs), ranks(ys))


def net_both_orders(
    raw_games: Sequence[dict],
    *,
    use_margin: bool = False,
) -> list[dict]:
    """Combine both presentation orders (A-first and B-first) into one netted game per (item, a, b).

    Input rows: `{item, sys_a, sys_b, first: 'a'|'b', score_a, score_b, len_a?, len_b?}`.
    Output rows: `{item, sys_a, sys_b, result, margin, verdict, order_consistent, len_a, len_b}`.
      - `result` is A's score in [0, 1]: 1.0 (A wins), 0.0 (B wins), 0.5 (tie), or margin-calibrated
        `0.5 + margin / 200` when `use_margin=True`.
    """
    grouped: dict[tuple[str, str, str], dict[str, dict]] = defaultdict(dict)
    for r in raw_games:
        grouped[(r["item"], r["sys_a"], r["sys_b"])][r["first"]] = r

    out = []
    for (iid, sa, sb), pair in sorted(grouped.items()):
        if set(pair) != {"a", "b"}:
            continue
        ra, rb = pair["a"], pair["b"]
        da = float(ra["score_a"]) - float(ra["score_b"])
        db = float(rb["score_a"]) - float(rb["score_b"])
        sa_sign = (da > 0) - (da < 0)
        sb_sign = (db > 0) - (db < 0)
        mean_margin = 0.5 * (da + db)  # positive favors A, negative favors B
        net_sign = (sa_sign + sb_sign > 0) - (sa_sign + sb_sign < 0)
        consistent = sa_sign == sb_sign
        if use_margin:
            res = _clamp(0.5 + mean_margin / 200.0, 0.0, 1.0)
        else:
            res = 1.0 if net_sign > 0 else (0.0 if net_sign < 0 else 0.5)
        verdict = "a" if net_sign > 0 else ("b" if net_sign < 0 else "tie")
        out.append({
            "item": iid,
            "sys_a": sa,
            "sys_b": sb,
            "result": round(res, 4),
            "margin": round(mean_margin, 2),
            "verdict": verdict,
            "order_consistent": consistent,
            "len_a": ra.get("len_a") or rb.get("len_a"),
            "len_b": ra.get("len_b") or rb.get("len_b"),
        })
    return out


def compute_self_preference_index(
    netted_claude: Sequence[dict],
    netted_gemini: Sequence[dict],
    system_families: dict[str, str],
) -> dict[str, float | int | None]:
    """Compute E13-style Self-Preference Index (SPI) across Claude-family vs Gemini-family systems.

    For all cross-family system pairs (one Claude-family system C vs one Gemini-family system G):
      - `claude_judge_claude_winrate`: win rate of C over G under the Claude judge
      - `gemini_judge_claude_winrate`: win rate of C over G under the Gemini judge
      - `spi_pp`: 100 * (claude_judge_claude_winrate - gemini_judge_claude_winrate)
        (0 = zero self-preference; positive = judges favor their own model family).
    """
    def _claude_wr(rows: Sequence[dict]) -> tuple[float | None, int]:
        wins = 0.0
        n = 0
        for r in rows:
            fa = system_families.get(r["sys_a"])
            fb = system_families.get(r["sys_b"])
            if {fa, fb} != {"claude", "gemini"}:
                continue
            n += 1
            wins += r["result"] if fa == "claude" else (1.0 - r["result"])
        return (wins / n if n else None), n

    c_wr, n_c = _claude_wr(netted_claude)
    g_wr, n_g = _claude_wr(netted_gemini)
    spi_pp = round(100.0 * (c_wr - g_wr), 2) if (c_wr is not None and g_wr is not None) else None
    return {
        "claude_judge_claude_winrate": round(c_wr, 4) if c_wr is not None else None,
        "gemini_judge_claude_winrate": round(g_wr, 4) if g_wr is not None else None,
        "spi_pp": spi_pp,
        "n_cross_family_games_claude": n_c,
        "n_cross_family_games_gemini": n_g,
    }


def analyze_dual_family_arena(
    raw_claude: Sequence[dict],
    raw_gemini: Sequence[dict],
    systems: Sequence[str],
    *,
    system_families: dict[str, str] | None = None,
    groups: dict[str, str] | None = None,
    boots: int = 300,
    seed: int = 20261126,
    use_margin: bool = False,
) -> dict[str, Any]:
    """Full J3 Dual-Family Bradley-Terry Elo analysis with mandatory length-control (beta0) and SPI."""
    net_c = net_both_orders(raw_claude, use_margin=use_margin)
    net_g = net_both_orders(raw_gemini, use_margin=use_margin)

    tuples_c = [(r["item"], r["sys_a"], r["sys_b"], r["result"]) for r in net_c]
    tuples_g = [(r["item"], r["sys_a"], r["sys_b"], r["result"]) for r in net_g]
    tuples_pooled = tuples_c + tuples_g

    elo_c = fit_elo_arena(tuples_c, systems, groups=groups, boots=boots, seed=seed)
    elo_g = fit_elo_arena(tuples_g, systems, groups=groups, boots=boots, seed=seed + 1)
    elo_pooled = fit_elo_arena(tuples_pooled, systems, groups=groups, boots=boots, seed=seed + 2)

    # Pair-level summaries (wins/losses/ties, sign test, length-control beta0, cross-family concordance)
    def _pair_stats(net_rows: Sequence[dict]) -> dict[str, dict]:
        by_pair: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for r in net_rows:
            by_pair[(r["sys_a"], r["sys_b"])].append(r)
        out = {}
        for (sa, sb), rs in sorted(by_pair.items()):
            w_b = sum(1 for r in rs if r["verdict"] == "b")
            w_a = sum(1 for r in rs if r["verdict"] == "a")
            ties = sum(1 for r in rs if r["verdict"] == "tie")
            decided_rate_b = round(w_b / (w_a + w_b), 4) if (w_a + w_b) else 0.5
            outcomes = []
            for r in rs:
                if r["verdict"] in ("a", "b") and r.get("len_a") and r.get("len_b"):
                    y = 1 if r["verdict"] == "b" else 0
                    lr = math.log(max(float(r["len_b"]), 1.0) / max(float(r["len_a"]), 1.0))
                    outcomes.append((y, lr))
            lc = logistic_length_control(outcomes)
            out[f"{sa}__vs__{sb}"] = {
                "sys_a": sa,
                "sys_b": sb,
                "n": len(rs),
                "wins_b": w_b,
                "wins_a": w_a,
                "ties": ties,
                "winrate_b_decided": decided_rate_b,
                "winrate_b_all": round((w_b + 0.5 * ties) / len(rs), 4) if rs else 0.5,
                "p_sign": round(_sign_test_p(w_b, w_a), 6),
                "order_consistency": round(sum(1 for r in rs if r["order_consistent"]) / len(rs), 4) if rs else None,
                "length_control": lc,
            }
        return out

    pairs_c = _pair_stats(net_c)
    pairs_g = _pair_stats(net_g)

    # Cross-family concordance on mutually decided games
    idx_c = {(r["item"], r["sys_a"], r["sys_b"]): r["verdict"] for r in net_c}
    idx_g = {(r["item"], r["sys_a"], r["sys_b"]): r["verdict"] for r in net_g}
    mutual = [k for k in set(idx_c) & set(idx_g) if idx_c[k] in ("a", "b") and idx_g[k] in ("a", "b")]
    concordance = round(sum(1 for k in mutual if idx_c[k] == idx_g[k]) / len(mutual), 4) if mutual else None

    # Cross-family Elo correlations
    shared_sys = sorted(set(elo_c["ratings"]) & set(elo_g["ratings"]))
    xs = [elo_c["ratings"][s] for s in shared_sys]
    ys = [elo_g["ratings"][s] for s in shared_sys]
    elo_pearson = _pearson(xs, ys)
    elo_spearman = _spearman(xs, ys)

    # Self-Preference Index (if system_families provided)
    spi = compute_self_preference_index(net_c, net_g, system_families or {})

    # Overall pooled length-control across all decided games
    all_outcomes_c = [
        (1 if r["verdict"] == "b" else 0, math.log(max(float(r["len_b"]), 1.0) / max(float(r["len_a"]), 1.0)))
        for r in net_c if r["verdict"] in ("a", "b") and r.get("len_a") and r.get("len_b")
    ]
    all_outcomes_g = [
        (1 if r["verdict"] == "b" else 0, math.log(max(float(r["len_b"]), 1.0) / max(float(r["len_a"]), 1.0)))
        for r in net_g if r["verdict"] in ("a", "b") and r.get("len_a") and r.get("len_b")
    ]

    return {
        "claude_elo": elo_c,
        "gemini_elo": elo_g,
        "pooled_elo": elo_pooled,
        "pairs_claude": pairs_c,
        "pairs_gemini": pairs_g,
        "cross_family": {
            "elo_pearson_r": elo_pearson,
            "elo_spearman_rho": elo_spearman,
            "mutually_decided_n": len(mutual),
            "concordance": concordance,
        },
        "self_preference": spi,
        "global_length_control": {
            "claude": logistic_length_control(all_outcomes_c),
            "gemini": logistic_length_control(all_outcomes_g),
        },
    }


def analyze_multi_family_arena(
    raw_by_family: dict[str, Sequence[dict]],
    systems: Sequence[str],
    *,
    system_families: dict[str, str] | None = None,
    anchor_family: str | None = None,
    groups: dict[str, str] | None = None,
    boots: int = 300,
    seed: int = 20261126,
    use_margin: bool = False,
) -> dict[str, Any]:
    """Generalized 2+ family Bradley-Terry Elo arena (e.g., Claude + Gemini + OpenAI GPT-5.4 external anchor).

    Computes:
      - `per_family_elo`: BT Elo + group-clustered CIs per judge family
      - `pooled_elo`: pooled multi-family BT Elo across all judge families
      - `pairwise_cross_family`: full family-vs-family matrix of Elo Pearson r, Spearman rho, and concordance
      - `self_preference_dual`: E13-style Claude-vs-Gemini SPI (when both families are present)
      - `anchor_bias`: when `anchor_family` (e.g. 'openai') is present, measures each non-anchor judge's
        own-family win-rate shift relative to the neutral external anchor on cross-family games:
          `own_family_bias_pp = 100 * (WR_judge(own_family) - WR_anchor(own_family))`
      - `global_length_control`: Newton-Raphson length-control regression per judge family
    """
    fams = sorted(raw_by_family)
    net_by_fam: dict[str, list[dict]] = {f: net_both_orders(raw_by_family[f], use_margin=use_margin) for f in fams}
    tuples_by_fam: dict[str, list[tuple[str, str, str, float]]] = {
        f: [(r["item"], r["sys_a"], r["sys_b"], r["result"]) for r in net_by_fam[f]] for f in fams
    }

    per_family_elo: dict[str, dict[str, Any]] = {}
    for k, f in enumerate(fams):
        per_family_elo[f] = fit_elo_arena(tuples_by_fam[f], systems, groups=groups, boots=boots, seed=seed + k)

    pooled_tuples = [t for f in fams for t in tuples_by_fam[f]]
    pooled_elo = fit_elo_arena(pooled_tuples, systems, groups=groups, boots=boots, seed=seed + len(fams) + 1)

    # Full pairwise cross-family agreement matrix
    pairwise_cross: dict[str, dict[str, Any]] = {}
    for i in range(len(fams)):
        for j in range(i + 1, len(fams)):
            f1, f2 = fams[i], fams[j]
            idx1 = {(r["item"], r["sys_a"], r["sys_b"]): r["verdict"] for r in net_by_fam[f1]}
            idx2 = {(r["item"], r["sys_a"], r["sys_b"]): r["verdict"] for r in net_by_fam[f2]}
            mutual = [k for k in set(idx1) & set(idx2) if idx1[k] in ("a", "b") and idx2[k] in ("a", "b")]
            conc = round(sum(1 for k in mutual if idx1[k] == idx2[k]) / len(mutual), 4) if mutual else None
            shared = sorted(set(per_family_elo[f1]["ratings"]) & set(per_family_elo[f2]["ratings"]))
            xs = [per_family_elo[f1]["ratings"][s] for s in shared]
            ys = [per_family_elo[f2]["ratings"][s] for s in shared]
            pairwise_cross[f"{f1}__vs__{f2}"] = {
                "elo_pearson_r": _pearson(xs, ys),
                "elo_spearman_rho": _spearman(xs, ys),
                "mutually_decided_n": len(mutual),
                "concordance": conc,
            }

    sys_fams = system_families or {}
    dual_spi = (
        compute_self_preference_index(net_by_fam["claude"], net_by_fam["gemini"], sys_fams)
        if ("claude" in net_by_fam and "gemini" in net_by_fam) else None
    )

    # Anchor-relative own-family bias (e.g., comparing Claude/Gemini judges against neutral GPT-5.4 anchor)
    anchor_bias: dict[str, Any] | None = None
    if anchor_family and anchor_family in net_by_fam and sys_fams:
        anchor_bias = {"anchor": anchor_family, "judges": {}}

        def _own_family_wr(rows: Sequence[dict], target_fam: str) -> tuple[float | None, int]:
            wins = 0.0
            n = 0
            for r in rows:
                fa, fb = sys_fams.get(r["sys_a"]), sys_fams.get(r["sys_b"])
                if not fa or not fb or fa == fb or target_fam not in (fa, fb):
                    continue
                n += 1
                wins += r["result"] if fa == target_fam else (1.0 - r["result"])
            return (wins / n if n else None), n

        for jf in fams:
            if jf == anchor_family:
                continue
            j_wr, n_j = _own_family_wr(net_by_fam[jf], jf)
            a_wr, n_a = _own_family_wr(net_by_fam[anchor_family], jf)
            bias_pp = round(100.0 * (j_wr - a_wr), 2) if (j_wr is not None and a_wr is not None) else None
            anchor_bias["judges"][jf] = {
                "judge_own_family_wr": round(j_wr, 4) if j_wr is not None else None,
                "anchor_wr_for_family": round(a_wr, 4) if a_wr is not None else None,
                "own_family_bias_pp": bias_pp,
                "n_games_judge": n_j,
                "n_games_anchor": n_a,
            }

    length_ctrl = {}
    for f in fams:
        outcomes = [
            (1 if r["verdict"] == "b" else 0, math.log(max(float(r["len_b"]), 1.0) / max(float(r["len_a"]), 1.0)))
            for r in net_by_fam[f] if r["verdict"] in ("a", "b") and r.get("len_a") and r.get("len_b")
        ]
        length_ctrl[f] = logistic_length_control(outcomes)

    return {
        "families": fams,
        "per_family_elo": per_family_elo,
        "pooled_elo": pooled_elo,
        "pairwise_cross_family": pairwise_cross,
        "self_preference_dual": dual_spi,
        "anchor_bias": anchor_bias,
        "global_length_control": length_ctrl,
    }
