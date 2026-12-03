#!/usr/bin/env python3
"""Build offline Tibetan Buddhist philological lexicon SQLite database for J2 evidence-armed judging
and Tibetan corpus analysis.

Inputs (fetched by scripts/fetch_tibetan_lexicons.sh from christiansteinert/tibetan-dictionary@09cc478b8210):
  data/raw/lexicons/01-Hopkins2015
  data/raw/lexicons/02-RangjungYeshe
  data/raw/lexicons/09-DanMartin
  data/raw/lexicons/15-Hopkins-Skt2015
  data/raw/lexicons/21-Mahavyutpatti-Skt
  data/raw/lexicons/22-Yogacharabhumi-glossary
  data/raw/lexicons/26-Verbinator
  data/raw/lexicons/43-84000Dict
  data/raw/lexicons/44-84000Definitions
  data/raw/lexicons/46-84000Skt
  data/raw/lexicons/52-ITLR
  data/raw/lexicons/55-brda_dkrol_gser_gyi_me_long

Output:
  data/processed/lexicon_bo/lexicon.sqlite

SQLite Schema:
  - entries(id, term_bo, term_wylie, source, definition, is_sanskrit, is_old_tibetan, is_verb, priority)
      INDEX idx_entries_bo ON entries(term_bo)
      INDEX idx_entries_wylie ON entries(term_wylie)
  - skt_equivalents(term_bo, term_wylie, skt, source)
      INDEX idx_skt_bo ON skt_equivalents(term_bo)
  - false_friends(term_bo PRIMARY KEY, term_wylie, skt, buddhist_sense, ordinary_trap, domain)
  - meta(key PRIMARY KEY, value)

Usage:
  python3 translation/scripts/build_lexicon_sqlite.py
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RAW_DIR = REPO / "data" / "raw" / "lexicons"
OUT_DB = REPO / "data" / "processed" / "lexicon_bo" / "lexicon.sqlite"

# ---------------------------------------------------------------------------
# Deterministic EWTS Wylie -> Tibetan Unicode converter (pure Python, zero deps)
# ---------------------------------------------------------------------------

CONSONANTS: dict[str, str] = {
    "k": "\u0f40", "kh": "\u0f41", "g": "\u0f42", "gh": "\u0f43", "ng": "\u0f44",
    "c": "\u0f45", "ch": "\u0f46", "j": "\u0f47", "ny": "\u0f49",
    "T": "\u0f4a", "Th": "\u0f4b", "D": "\u0f4c", "Dh": "\u0f4d", "N": "\u0f4e",
    "t": "\u0f4f", "th": "\u0f50", "d": "\u0f51", "dh": "\u0f52", "n": "\u0f53",
    "p": "\u0f54", "ph": "\u0f55", "b": "\u0f56", "bh": "\u0f57", "m": "\u0f58",
    "ts": "\u0f59", "tsh": "\u0f5a", "dz": "\u0f5b", "dzh": "\u0f5c",
    "w": "\u0f5d", "zh": "\u0f5e", "z": "\u0f5f", "'": "\u0f60",
    "y": "\u0f61", "r": "\u0f62", "l": "\u0f63", "sh": "\u0f64",
    "Sh": "\u0f65", "s": "\u0f66", "h": "\u0f67", "a": "\u0f68",
    "f": "\u0f55\u0f39", "v": "\u0f56\u0f39",
}

SUBJOINED: dict[str, str] = {
    "k": "\u0f90", "kh": "\u0f91", "g": "\u0f92", "gh": "\u0f93", "ng": "\u0f94",
    "c": "\u0f95", "ch": "\u0f96", "j": "\u0f97", "ny": "\u0f99",
    "T": "\u0f9a", "Th": "\u0f9b", "D": "\u0f9c", "Dh": "\u0f9d", "N": "\u0f9e",
    "t": "\u0f9f", "th": "\u0fa0", "d": "\u0fa1", "dh": "\u0fa2", "n": "\u0fa3",
    "p": "\u0fa4", "ph": "\u0fa5", "b": "\u0fa6", "bh": "\u0fa7", "m": "\u0fa8",
    "ts": "\u0fa9", "tsh": "\u0faa", "dz": "\u0fab", "dzh": "\u0fac",
    "w": "\u0fad", "zh": "\u0fae", "z": "\u0faf", "'": "\u0fb0",
    "y": "\u0fb1", "r": "\u0fb2", "l": "\u0fb3", "sh": "\u0fb4",
    "Sh": "\u0fb5", "s": "\u0fb6", "h": "\u0fb7", "a": "\u0fb8",
    "f": "\u0fa5\u0f39", "v": "\u0fa6\u0f39",
}

VOWELS: dict[str, str] = {
    "a": "",
    "i": "\u0f72",
    "u": "\u0f74",
    "e": "\u0f7a",
    "o": "\u0f7c",
    "A": "\u0f71",
    "I": "\u0f71\u0f72",
    "U": "\u0f71\u0f74",
    "ai": "\u0f7b",
    "au": "\u0f7d",
    "-i": "\u0f80",
    "-I": "\u0f71\u0f80",
}

# Standard Tibetan superscribed stacks (head -> set of allowed subjoined roots)
SUPERSCRIBED: dict[str, set[str]] = {
    "r": {"k", "g", "ng", "j", "ny", "t", "d", "n", "b", "m", "ts", "dz"},
    "l": {"k", "g", "ng", "c", "j", "t", "d", "p", "b", "h"},
    "s": {"k", "g", "ng", "ny", "t", "d", "n", "p", "b", "m", "ts"},
}

# Standard Tibetan subscribed letters
SUB_Y = {"k", "kh", "g", "p", "ph", "b", "m"}
SUB_R = {"k", "kh", "g", "t", "th", "d", "n", "p", "ph", "b", "m", "sh", "s", "h"}
SUB_L = {"k", "g", "b", "z", "r", "s"}
SUB_W = {"k", "kh", "g", "c", "ny", "t", "d", "ts", "tsh", "zh", "z", "r", "l", "sh", "s", "h"}

PREFIXES: dict[str, set[str]] = {
    "g": {"c", "ny", "t", "d", "n", "ts", "zh", "z", "y", "sh", "s"},
    "d": {"k", "g", "ng", "p", "b", "m"},
    "b": {"k", "g", "c", "t", "d", "ts", "zh", "z", "sh", "s", "r", "l"},
    "m": {"kh", "g", "ng", "ch", "j", "ny", "th", "d", "n", "tsh", "dz"},
    "'": {"kh", "g", "ch", "j", "th", "d", "ph", "b", "tsh", "dz"},
}

CONS_TOKENS = sorted([k for k in CONSONANTS if k != "a"], key=len, reverse=True)
VOWEL_TOKENS = sorted(VOWELS.keys(), key=len, reverse=True)


def _match_token(s: str, pos: int, tokens: list[str]) -> str | None:
    for t in tokens:
        if s.startswith(t, pos):
            return t
    return None


def _parse_wylie_syllable(syl: str) -> str:
    """Convert one EWTS Wylie syllable (without spaces/shad) to Tibetan Unicode."""
    if not syl:
        return ""
    # Handle trailing Sanskrit anusvara / visarga
    trail = ""
    if syl.endswith("~M`"):
        trail = "\u0f82"
        syl = syl[:-3]
    elif syl.endswith("~M"):
        trail = "\u0f83"
        syl = syl[:-2]
    elif syl.endswith("M"):
        trail = "\u0f7e"
        syl = syl[:-1]
    elif syl.endswith("H"):
        trail = "\u0f7f"
        syl = syl[:-1]

    # Tokenize into consonants, vowels, explicit '+' stacks, and '.' disambiguators
    parts: list[tuple[str, str]] = []  # (kind, val): 'C', 'V', '+', '.'
    i = 0
    n = len(syl)
    while i < n:
        ch = syl[i]
        if ch in ("+", "."):
            parts.append((ch, ch))
            i += 1
            continue
        # Special Sanskrit vocalic r-i / l-i
        if syl.startswith("r-i", i):
            parts.append(("C", "r"))
            parts.append(("V", "-i"))
            i += 3
            continue
        if syl.startswith("l-i", i):
            parts.append(("C", "l"))
            parts.append(("V", "-i"))
            i += 3
            continue
        v = _match_token(syl, i, VOWEL_TOKENS)
        if v is not None:
            parts.append(("V", v))
            i += len(v)
            continue
        c = _match_token(syl, i, CONS_TOKENS)
        if c is not None:
            parts.append(("C", c))
            i += len(c)
            continue
        # Unknown char -> keep raw
        parts.append(("X", ch))
        i += 1

    # Find first vowel index
    v_idx = next((idx for idx, (k, _) in enumerate(parts) if k == "V"), None)
    if v_idx is None:
        # Consonant-only (e.g. abbreviation or bare consonant)
        out = []
        idx = 0
        while idx < len(parts):
            k, val = parts[idx]
            if k == "C":
                out.append(CONSONANTS[val])
                while idx + 2 < len(parts) and parts[idx + 1][0] == "+" and parts[idx + 2][0] == "C":
                    out.append(SUBJOINED[parts[idx + 2][1]])
                    idx += 2
            elif k == "X":
                out.append(val)
            idx += 1
        return "".join(out) + trail

    onset = parts[:v_idx]
    vowel = parts[v_idx][1]
    coda = parts[v_idx + 1:]

    # Build onset stack(s)
    out: list[str] = []
    if not onset:
        # Vowel-initial syllable (a-chen ཨ + vowel)
        out.append("\u0f68" + VOWELS[vowel])
    elif any(k == "." for k, _ in onset):
        # Disambiguated prefix + root (e.g. g.yag -> g . y -> གཡག)
        dot_i = next(idx for idx, (k, _) in enumerate(onset) if k == ".")
        for k, val in onset[:dot_i]:
            if k == "C":
                out.append(CONSONANTS[val])
        rem = [val for k, val in onset[dot_i + 1:] if k == "C"]
        if rem:
            out.append(CONSONANTS[rem[0]])
            for sub in rem[1:]:
                out.append(SUBJOINED[sub])
        out.append(VOWELS[vowel])
    elif any(k == "+" for k, _ in onset):
        # Explicit Sanskrit/stacked '+' notation
        idx = 0
        while idx < len(onset):
            k, val = onset[idx]
            if k == "C":
                out.append(CONSONANTS[val])
                while idx + 2 < len(onset) and onset[idx + 1][0] == "+" and onset[idx + 2][0] == "C":
                    out.append(SUBJOINED[onset[idx + 2][1]])
                    idx += 2
            idx += 1
        out.append(VOWELS[vowel])
    else:
        cs = [val for k, val in onset if k == "C"]
        # Determine if cs[0] is a prefix vs superscribed/root
        prefix = None
        stack = cs
        if len(cs) >= 2:
            c0, c1 = cs[0], cs[1]
            # Check if cs is a valid stack without prefix:
            # 1) superscribed + root (+ sub)
            is_super = c0 in SUPERSCRIBED and c1 in SUPERSCRIBED[c0]
            # 2) root + subscribed y/r/l/w
            is_sub_pair = (
                len(cs) == 2 and (
                    (c1 == "y" and c0 in SUB_Y)
                    or (c1 == "r" and c0 in SUB_R)
                    or (c1 == "l" and c0 in SUB_L)
                    or (c1 == "w" and c0 in SUB_W)
                )
            )
            is_sub_triple = (
                len(cs) == 3 and (
                    (c1 in ("y", "r") and c2_is_w(cs[2]) and ((c1 == "y" and c0 in SUB_Y) or (c1 == "r" and c0 in SUB_R)))
                    or (c0 in SUPERSCRIBED and c1 in SUPERSCRIBED[c0] and (
                        (cs[2] == "y" and c1 in SUB_Y) or (cs[2] == "r" and c1 in SUB_R) or (cs[2] == "w" and c1 in SUB_W)
                    ))
                )
            )
            if not is_super and not is_sub_pair and not is_sub_triple:
                if c0 in PREFIXES:
                    prefix = c0
                    stack = cs[1:]
            elif c0 in PREFIXES and len(cs) >= 3:
                # e.g., brgya (b + r + g + y), bsgom (b + s + g), dbyangs (d + b + y), brjod (b + r + j)
                # Note: b + l + a = bla (no prefix), b + l + t + a = blta (b prefix + lta)!
                if c0 == "b" and c1 in ("r", "l", "s") and cs[2] in SUPERSCRIBED.get(c1, set()):
                    prefix = c0
                    stack = cs[1:]
                elif c0 in PREFIXES and c1 in PREFIXES[c0] and (
                    (cs[2] == "y" and c1 in SUB_Y)
                    or (cs[2] == "r" and c1 in SUB_R)
                    or (cs[2] == "l" and c1 in SUB_L)
                    or (cs[2] == "w" and c1 in SUB_W)
                ):
                    # e.g. dbyangs, bgyi, 'gyur, mkhyen, mnyam, sbyor? Wait: s is not in PREFIXES!
                    prefix = c0
                    stack = cs[1:]
                elif c0 == "b" and c1 in ("r", "l") and not (c1 == "l" and len(cs) == 2):
                    prefix = c0
                    stack = cs[1:]

        if prefix:
            out.append(CONSONANTS[prefix])
        if stack:
            out.append(CONSONANTS[stack[0]])
            for sub in stack[1:]:
                out.append(SUBJOINED.get(sub, CONSONANTS.get(sub, sub)))
        out.append(VOWELS[vowel])

    # Coda (suffixes, secondary vowels like 'i / 'o / 'am / 'ang / 'is)
    idx = 0
    while idx < len(coda):
        k, val = coda[idx]
        if k == "C":
            out.append(CONSONANTS[val])
            while idx + 2 < len(coda) and coda[idx + 1][0] == "+" and coda[idx + 2][0] == "C":
                out.append(SUBJOINED[coda[idx + 2][1]])
                idx += 2
        elif k == "V":
            out.append(VOWELS[val])
        elif k == "X":
            out.append(val)
        idx += 1

    return "".join(out) + trail


def c2_is_w(c: str) -> bool:
    return c == "w"


def wylie_to_unicode(wylie: str) -> str:
    """Convert an EWTS Wylie phrase into NFC Tibetan Unicode (tsheg-separated syllables, no trailing tsheg)."""
    s = wylie.strip()
    if not s:
        return ""
    # Strip trailing punctuation / shad markers for clean headword matching
    s = re.sub(r"[/|;]+$", "", s).strip()
    # Split on spaces, preserving explicit '/' if internal
    tokens = [t for t in re.split(r"\s+", s) if t and t not in ("/", "//", "_")]
    syls = []
    for tok in tokens:
        # Handle enclitic apostrophe vowel suffixes fused onto a syllable like rgyal po'i -> rgyal po'i
        # Already handled cleanly in coda of _parse_wylie_syllable!
        # Strip stray punctuation around token
        tok_clean = tok.strip("/,;()[]{}")
        if not tok_clean:
            continue
        syls.append(_parse_wylie_syllable(tok_clean))
    res = "\u0f0b".join(s for s in syls if s)
    return unicodedata.normalize("NFC", res)


def normalize_bo_key(text: str) -> str:
    """Normalize a Tibetan Unicode term for dictionary lookup (NFC, strip trailing tsheg/shad/spaces)."""
    s = unicodedata.normalize("NFC", text).replace("\u0f0c", "\u0f0b").strip()
    s = re.sub(r"[\u0f0b\u0f0d\u0f0e\u0f14\s]+$", "", s)
    s = re.sub(r"^[\u0f0b\u0f0d\u0f0e\u0f14\s]+", "", s)
    return s


# Self-test critical Tibetan Buddhist terms before building DB!
_WYLIE_TESTS = {
    "sangs rgyas": "སངས་རྒྱས",
    "bcom ldan 'das": "བཅོམ་ལྡན་འདས",
    "de bzhin gshegs pa": "དེ་བཞིན་གཤེགས་པ",
    "byang chub sems dpa'": "བྱང་ཆུབ་སེམས་དཔའ",
    "stong pa nyid": "སྟོང་པ་ཉིད",
    "rnam par rtog pa": "རྣམ་པར་རྟོག་པ",
    "g.yeng ba": "གཡེང་བ",
    "brgyad": "བརྒྱད",
    "bsgom pa": "བསྒོམ་པ",
    "dbyangs": "དབྱངས",
    "skye mched": "སྐྱེ་མཆེད",
    "'du byed": "འདུ་བྱེད",
    "phung po": "ཕུང་པོ",
    "chos nyid": "ཆོས་ཉིད",
    "rten 'brel": "རྟེན་འབྲེལ",
    "blta ba": "བལྟ་བ",
    "bla ma": "བླ་མ",
    "rgyal po'i": "རྒྱལ་པོའི",
}


def self_test_wylie() -> None:
    for w, want in _WYLIE_TESTS.items():
        got = wylie_to_unicode(w)
        assert got == unicodedata.normalize("NFC", want), f"Wylie mismatch for {w!r}: got {got!r}, want {want!r}"


# ---------------------------------------------------------------------------
# Curated Classical Tibetan Buddhist False Friends (for J2 Evidence-Armed Judge)
# ---------------------------------------------------------------------------

TIBETAN_FALSE_FRIENDS: list[tuple[str, str, str, str, str, str]] = [
    # (term_bo, term_wylie, skt, buddhist_sense, ordinary_trap, domain)
    ("ཆོས", "chos", "dharma", "phenomenon, constituent factor, doctrinal teaching, or quality (context-dependent)", "religion / duty (when metaphysical 'phenomenon/factor' is meant)", "ontology"),
    ("ཆོས་ཉིད", "chos nyid", "dharmatā", "true nature of phenomena, reality-itself (distinct from chos can 'phenomenon/subject')", "religiosity / spirituality", "ontology"),
    ("ཆོས་ཅན", "chos can", "dharmin", "property-possessor, subject of a syllogism, or conditioned phenomenon", "religious person / pious", "pramana"),
    ("ཕུང་པོ", "phung po", "skandha", "psychophysical aggregate (form, feeling, perception, formations, consciousness)", "heap / pile / corpse / body", "abhidharma"),
    ("སྐྱེ་མཆེད", "skye mched", "āyatana", "sense-source / sense-field (six internal faculties and six external objects)", "birthplace / origin / proliferation", "abhidharma"),
    ("ཁམས", "khams", "dhātu", "element / perceptual sphere (18 dhātus) or realm of existence (3 realms)", "region / territory / Kham / bodily constitution", "abhidharma"),
    ("འདུ་བྱེད", "du byed", "saṃskāra", "volitional/conditioning formation, mental factor, or karmically conditioned phenomenon", "action / crafting / assembly / gathering", "abhidharma"),
    ("ཚོར་བ", "tshor ba", "vedanā", "hedonic feeling-tone (pleasant, unpleasant, or neutral)", "emotion / passion / sensitivity", "abhidharma"),
    ("འདུ་ཤེས", "du shes", "saṃjñā", "discriminative perception / conceptual identification / ideation", "notion / opinion / attitude", "abhidharma"),
    ("རྣམ་ཤེས", "rnam shes", "vijñāna", "dualistic/conceptual consciousness (distinct from ye shes 'primordial/non-conceptual gnosis')", "soul / spirit / wisdom", "yogacara"),
    ("ཡེ་ཤེས", "ye shes", "jñāna", "non-conceptual gnosis / primordial/transcendent wisdom (distinct from rnam shes)", "ordinary knowledge / consciousness", "mahayana"),
    ("ཤེས་རབ", "shes rab", "prajñā", "discriminating wisdom / insight into reality", "intelligence / cleverness / scholarship", "mahayana"),
    ("ཀུན་རྫོབ", "kun rdzob", "saṃvṛti", "conventional / relative / concealing truth (distinct from don dam 'ultimate')", "universal illusion / complete falsehood", "madhyamaka"),
    ("དོན་དམ", "don dam", "paramārtha", "ultimate reality / ultimate truth", "sacred purpose / noble meaning", "madhyamaka"),
    ("སྟོང་པ་ཉིད", "stong pa nyid", "śūnyatā", "emptiness (absence of intrinsic/independent existence)", "nothingness / void / nihilism", "madhyamaka"),
    ("བདག་མེད", "bdag med", "anātman / nairātmya", "selflessness / absence of intrinsic selfhood (of person or phenomena)", "altruism / unselfishness", "madhyamaka"),
    ("སྤྲོས་པ", "spros pa", "prapañca", "conceptual proliferation / discursive elaboration", "spreading / expansion / complexity", "madhyamaka"),
    ("རྣམ་པར་རྟོག་པ", "rnam par rtog pa", "vikalpa", "conceptual thought / discursive construction / dichotomizing ideation", "doubt / suspicion / worry", "yogacara"),
    ("ལས", "las", "karma", "intentional action and its moral/causal imprint", "work / job / chore / task", "general"),
    ("ཟག་པ", "zag pa", "āsrava", "taint / mental outflow / contamination (cf. zag med 'untainted')", "leaking / dripping / exhaustion", "abhidharma"),
    ("སྲིད་པ", "srid pa", "bhava", "conditioned cyclic existence / becoming", "possibility / politics / governance", "abhidharma"),
    ("བག་ཆགས", "bag chags", "vāsanā", "habitual propensity / latent karmic imprint / predisposition", "instinct / habit / personality", "yogacara"),
    ("ཉོན་མོངས", "nyon mongs", "kleśa", "mental affliction / defilement", "suffering / misery / fatigue", "abhidharma"),
    ("གཟུགས", "gzugs", "rūpa", "physical form / materiality / visible form", "shape / appearance / figure", "abhidharma"),
    ("དངོས་པོ", "dngos po", "bhāva / vastu", "causally effective entity / functional thing (often contrasted with dngos med)", "physical object / material goods", "pramana"),
    ("ངོ་བོ་ཉིད", "ngo bo nyid", "svabhāva", "intrinsic nature / essence / own-being", "identity / personality / face", "madhyamaka"),
    ("རང་བཞིན", "rang bzhin", "svabhāva / prakṛti", "intrinsic nature / inherent existence (or natural state in Dzogchen/Tantra)", "nature / personality / naturally", "madhyamaka"),
    ("མཚན་ཉིད", "mtshan nyid", "lakṣaṇa", "defining characteristic / mark / definition", "sign / omen / philosophy", "pramana"),
    ("དམིགས་པ", "dmigs pa", "ālambana", "cognitive referent / object of apprehension / focal support", "target / goal / intention", "yogacara"),
    ("གཟུང་འཛིན", "gzung 'dzin", "grāhya-grāhaka", "apprehended-object and apprehending-subject duality", "grasping and holding / attachment", "yogacara"),
    ("བྱང་ཆུབ", "byang chub", "bodhi", "awakening / enlightenment", "purity / perfection", "mahayana"),
    ("སེམས་བསྐྱེད", "sems bskyed", "bodhicittotpāda", "generation of the mind of awakening (bodhicitta)", "making up one's mind / enthusiasm", "mahayana"),
    ("བཟོད་པ", "bzod pa", "kṣānti", "forbearance / patient endurance / cognitive receptivity (to emptiness)", "forgiveness / tolerance", "mahayana"),
    ("དྲན་པ", "dran pa", "smṛti", "mindfulness / non-forgetful recollection", "memory / missing someone", "meditation"),
    ("སྒོམ་པ", "sgom pa", "bhāvanā", "meditative cultivation / familiarization", "imagining / thinking about", "meditation"),
    ("ཞི་གནས", "zhi gnas", "śamatha", "calm abiding / meditative quiescence", "peaceful dwelling / calm rest", "meditation"),
    ("ལྷག་མཐོང", "lhag mthong", "vipaśyanā", "special insight / penetrative discernment", "superior vision / extra sight", "meditation"),
    ("ཐབས", "thabs", "upāya", "skillful means / method (paired with shes rab)", "trick / strategy / way", "mahayana"),
    ("རྟེན་འབྲེལ", "rten 'brel", "pratītyasamutpāda", "dependent origination / interdependence (or auspicious omen in ritual)", "good luck / auspiciousness (when philosophical causality is meant)", "madhyamaka"),
    ("ཐེག་པ", "theg pa", "yāna", "spiritual vehicle / path (Śrāvakayāna, Mahāyāna, etc.)", "cart / carriage / endurance", "general"),
    ("འགོག་པ", "gog pa", "nirodha", "cessation (Third Noble Truth; meditative cessation)", "blocking / stopping / prohibition", "abhidharma"),
    ("བདེན་པ", "bden pa", "satya", "truth / reality (Four Noble Truths, Two Truths)", "honesty / sincerity / truly", "general"),
    ("གང་ཟག", "gang zag", "pudgala", "person / individual (imputed on the aggregates)", "someone / whoever", "abhidharma"),
    ("ཚད་མ", "tshad ma", "pramāṇa", "valid cognition / epistemic warrant / authoritative source", "measure / standard / size", "pramana"),
    ("གཏན་ཚིགས", "gtan tshigs", "hetu / liṅga", "probative reason / logical sign in an inference", "eternal word / proverb / logic", "pramana"),
    ("ཐལ་འགྱུར", "thal 'gyur", "prasaṅga", "absurd consequence / reductio ad absurdum", "transgression / passing beyond", "pramana"),
    ("རྟགས", "rtags", "liṅga / hetu", "logical reason / sign / mark", "symbol / omen / badge", "pramana"),
    ("མེད་དགག", "med dgag", "prasajyapratiṣedha", "non-affirming negation (negates without implying an alternative)", "negation of non-existence", "pramana"),
    ("མ་ཡིན་དགག", "ma yin dgag", "paryudāsapratiṣedha", "affirming / implicative negation", "denial of 'not being'", "pramana"),
]

# Source config: (filename, priority [lower=better], is_sanskrit, is_old_tibetan, is_verb)
SOURCE_SPECS = [
    ("43-84000Dict", 1, 0, 0, 0),
    ("46-84000Skt", 1, 1, 0, 0),
    ("21-Mahavyutpatti-Skt", 1, 1, 0, 0),
    ("01-Hopkins2015", 2, 0, 0, 0),
    ("15-Hopkins-Skt2015", 2, 1, 0, 0),
    ("22-Yogacharabhumi-glossary", 2, 1, 0, 0),
    ("44-84000Definitions", 3, 0, 0, 0),
    ("02-RangjungYeshe", 3, 0, 0, 0),
    ("52-ITLR", 3, 1, 0, 0),
    ("09-DanMartin", 4, 0, 0, 0),
    ("26-Verbinator", 4, 0, 0, 1),
    ("55-brda_dkrol_gser_gyi_me_long", 4, 0, 1, 0),
]


def clean_def(d: str) -> str:
    d = re.sub(r"\\n", " ", d)
    d = re.sub(r"\s+", " ", d).strip()
    return d[:1200]


def main() -> int:
    self_test_wylie()
    OUT_DB.parent.mkdir(parents=True, exist_ok=True)
    if OUT_DB.exists():
        OUT_DB.unlink()

    con = sqlite3.connect(str(OUT_DB))
    cur = con.cursor()
    cur.executescript(
        """
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;

        CREATE TABLE entries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            term_bo TEXT NOT NULL,
            term_wylie TEXT NOT NULL,
            source TEXT NOT NULL,
            definition TEXT NOT NULL,
            is_sanskrit INTEGER NOT NULL DEFAULT 0,
            is_old_tibetan INTEGER NOT NULL DEFAULT 0,
            is_verb INTEGER NOT NULL DEFAULT 0,
            priority INTEGER NOT NULL DEFAULT 5
        );

        CREATE TABLE skt_equivalents (
            term_bo TEXT NOT NULL,
            term_wylie TEXT NOT NULL,
            skt TEXT NOT NULL,
            source TEXT NOT NULL
        );

        CREATE TABLE false_friends (
            term_bo TEXT PRIMARY KEY,
            term_wylie TEXT NOT NULL,
            skt TEXT NOT NULL,
            buddhist_sense TEXT NOT NULL,
            ordinary_trap TEXT NOT NULL,
            domain TEXT NOT NULL
        );

        CREATE TABLE meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )

    # Insert curated false friends
    for row in TIBETAN_FALSE_FRIENDS:
        bo = normalize_bo_key(row[0])
        cur.execute(
            "INSERT OR REPLACE INTO false_friends(term_bo, term_wylie, skt, buddhist_sense, ordinary_trap, domain) VALUES (?,?,?,?,?,?)",
            (bo, row[1], row[2], row[3], row[4], row[5]),
        )

    counts_by_src: dict[str, int] = {}
    total_entries = 0
    total_skt = 0

    for fname, prio, is_skt, is_ot, is_verb in SOURCE_SPECS:
        path = RAW_DIR / fname
        if not path.exists():
            raise FileNotFoundError(f"Missing lexicon file: {path} (run bash scripts/fetch_tibetan_lexicons.sh)")
        entry_rows = []
        skt_rows = []
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.rstrip("\r\n")
                if not line or line.startswith("#") or "|" not in line:
                    continue
                wylie_raw, defn_raw = line.split("|", 1)
                wylie = wylie_raw.strip()
                defn = clean_def(defn_raw)
                if not wylie or not defn:
                    continue
                bo = normalize_bo_key(wylie_to_unicode(wylie))
                if not bo or not re.search(r"[\u0f40-\u0fbc]", bo):
                    continue
                entry_rows.append((bo, wylie, fname, defn, is_skt, is_ot, is_verb, prio))
                if is_skt:
                    skt_rows.append((bo, wylie, defn[:240], fname))
        cur.executemany(
            "INSERT INTO entries(term_bo, term_wylie, source, definition, is_sanskrit, is_old_tibetan, is_verb, priority) VALUES (?,?,?,?,?,?,?,?)",
            entry_rows,
        )
        if skt_rows:
            cur.executemany(
                "INSERT INTO skt_equivalents(term_bo, term_wylie, skt, source) VALUES (?,?,?,?)",
                skt_rows,
            )
        counts_by_src[fname] = len(entry_rows)
        total_entries += len(entry_rows)
        total_skt += len(skt_rows)
        print(f"  loaded {fname:35s}: {len(entry_rows):7d} entries", flush=True)

    cur.executescript(
        """
        CREATE INDEX idx_entries_bo ON entries(term_bo);
        CREATE INDEX idx_entries_wylie ON entries(term_wylie);
        CREATE INDEX idx_entries_bo_prio ON entries(term_bo, priority);
        CREATE INDEX idx_skt_bo ON skt_equivalents(term_bo);
        """
    )

    unique_bo = cur.execute("SELECT COUNT(DISTINCT term_bo) FROM entries").fetchone()[0]
    meta = {
        "schema_version": "1",
        "source_repo": "christiansteinert/tibetan-dictionary@09cc478b82102d8d44cd77130c75d314d57d4c57",
        "total_entries": str(total_entries),
        "unique_term_bo": str(unique_bo),
        "total_skt_equivalents": str(total_skt),
        "false_friends_count": str(len(TIBETAN_FALSE_FRIENDS)),
        "counts_by_source": json.dumps(counts_by_src),
    }
    cur.executemany("INSERT INTO meta(key, value) VALUES (?,?)", list(meta.items()))
    con.commit()
    con.close()

    sha = hashlib.sha256(OUT_DB.read_bytes()).hexdigest()
    size_mb = OUT_DB.stat().st_size / (1024 * 1024)
    print(f"BUILT {OUT_DB} ({size_mb:.1f} MB, sha256={sha[:16]}, {total_entries:,} entries, {unique_bo:,} unique Tibetan headwords, {total_skt:,} Skt equivs, {len(TIBETAN_FALSE_FRIENDS)} false friends)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
