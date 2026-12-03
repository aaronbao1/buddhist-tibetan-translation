#!/usr/bin/env python3
"""Build work-level Tibetan canonical catalog (`data/processed/works_bo.json`) and
parsed Pedurma comparative apparatus (`data/processed/pedurma_durchen.json`).

Cross-references:
  - 64 fetched Esukhia Derge Kangyur (26) + Derge Tengyur (38) volume files
  - 84000/data-tei translation vs placeholder inventory (`data/raw/84000/data-tei-tree.txt`)
  - 84000/data-rdf Toh metadata (`data/raw/84000/data-rdf/toh*.rdf`)
  - dharmamitra-translation-catalogs (`data/raw/catalogs/dm-english.json`)
  - Pedurma Tengyur `Durchen.yml` apparatus (`data/raw/pedurma-tengyur/`)

Usage:
  python3 translation/scripts/build_works_catalog.py
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from lxml import etree

REPO = Path(__file__).resolve().parents[2]
RAW = REPO / "data" / "raw"
PROC = REPO / "data" / "processed"

# Well-known Tengyur śāstras with widely published English translations (excluded from `not_found`)
KNOWN_TRANSLATED_TENGYUR_TOH = {
    "D3786",  # Abhisamayālaṃkāra
    "D3824",  # Mūlamadhyamakakārikā
    "D3825",  # Yuktiṣaṣṭikā
    "D3827",  # Śūnyatāsaptati
    "D3828",  # Vigrahavyāvartanī
    "D3846",  # Catuḥśataka
    "D3853",  # Buddhapālitavṛtti
    "D3855",  # Prajñāpradīpa
    "D3856",  # Madhyamakahṛdaya
    "D3860",  # Prasannapadā
    "D3861",  # Madhyamakāvatāra
    "D3862",  # Madhyamakāvatārabhāṣya
    "D3871",  # Bodhicaryāvatāra
    "D3881",  # Madhyamakālaṃkāra
    "D3887",  # Bhāvanākrama I
    "D3888",  # Bhāvanākrama II
    "D3889",  # Bhāvanākrama III
    "D4020",  # Mahāyānasūtrālaṃkāra
    "D4021",  # Madhyāntavibhāga
    "D4022",  # Dharmadharmatāvibhāga
    "D4024",  # Ratnagotravibhāga (Uttaratantra)
    "D4025",  # Ratnagotravibhāgavyākhyā
    "D4035",  # Yogācārabhūmi (Bahubhūmikavastu)
    "D4036",  # Śrāvakabhūmi
    "D4037",  # Bodhisattvabhūmi
    "D4048",  # Mahāyānasaṃgraha
    "D4049",  # Abhidharmasamuccaya
    "D4055",  # Triṃśikā
    "D4056",  # Viṃśatikā
    "D4058",  # Trisvabhāvanirdeśa
    "D4089",  # Abhidharmakośakārikā
    "D4090",  # Abhidharmakośabhāṣya
    "D4158",  # Suhṛllekha
    "D4159",  # Ratnāvalī
    "D4203",  # Pramāṇasamuccaya
    "D4210",  # Pramāṇavārttika
    "D4211",  # Pramāṇaviniścaya
    "D4212",  # Nyāyabindu
    "D4266",  # Tattvasaṃgraha
}

# Section -> canonical stratum mapping
KANGYUR_STRATUM = {
    "འདུལ་བ།": "B01-vinaya",
    "འབུམ།": "B02-prajnaparamita",
    "ཉི་ཁྲི།": "B02-prajnaparamita",
    "ཁྲི་བརྒྱད།": "B02-prajnaparamita",
    "ཁྲི་པ།": "B02-prajnaparamita",
    "བརྒྱད་སྟོང་པ།.txt": "B02-prajnaparamita",
    "ཤེས་རབ་སྣ་ཚོགས།.txt": "B02-prajnaparamita",
    "ཕལ་ཆེན།": "B03-mahayana-sutra",
    "དཀོན་བརྩེགས།": "B03-mahayana-sutra",
    "མདོ་སྡེ།": "B03-mahayana-sutra",
    "རྒྱུད་འབུམ།": "B04-tantra-dharani",
    "རྙིང་རྒྱུད།": "B04-tantra-dharani",
    "གཟུངས་འདུས།": "B04-tantra-dharani",
    "དྲི་མེད་འོད།": "B04-tantra-dharani",
}

TENGYUR_STRATUM = {
    "འདུལ་བ།": "B01-vinaya",
    "ཤེར་ཕྱིན།": "B02-prajnaparamita",
    "རྒྱུད་འགྲེལ།": "B04-tantra-dharani",
    "དབུ་མ།": "B05-madhyamaka",
    "སེམས་ཙམ།": "B06-yogacara-cittamatra",
    "མངོན་པ།": "B07-abhidharma",
    "མདོ་སྡེ།": "B08-pramana-sutra-comm",
    "ཚད་མ།": "B08-pramana-sutra-comm",
    "བསྟོད་ཚོགས།": "B09-stotra-jataka-epistle",
    "སྐྱེས་རབས།": "B09-stotra-jataka-epistle",
    "འཁྲི་ཤིང།": "B09-stotra-jataka-epistle",
    "སྤྲིང་ཡིག": "B09-stotra-jataka-epistle",
}

STRATUM_SCHOOL = {
    "B01-vinaya": "Mūlasarvāstivāda Vinaya (འདུལ་བ)",
    "B02-prajnaparamita": "Prajñāpāramitā (ཤེར་ཕྱིན)",
    "B03-mahayana-sutra": "Mahāyāna Sūtra (མདོ་སྡེ)",
    "B04-tantra-dharani": "Vajrayāna Tantra / Dhāraṇī (རྒྱུད)",
    "B05-madhyamaka": "Madhyamaka (དབུ་མ)",
    "B06-yogacara-cittamatra": "Yogācāra / Cittamātra (སེམས་ཙམ)",
    "B07-abhidharma": "Abhidharma (མངོན་པ)",
    "B08-pramana-sutra-comm": "Pramāṇa & Sūtra Exegesis (ཚད་མ / མདོ་འགྲེལ)",
    "B09-stotra-jataka-epistle": "Stotra / Jātaka / Subhāṣita Verse (བསྟོད་ཚོགས / སྐྱེས་རབས)",
}

# Early imperial (`snga dar`, 8th-9th c.) translators
IMPERIAL_TRANSLATORS = [
    "ཡེ་ཤེས་སྡེ",
    "སྐ་བ་དཔལ་བརྩེགས",
    "དཔལ་བརྩེགས",
    "ཅོག་རོ་ཀླུའི་རྒྱལ་མཚན",
    "ཀླུའི་རྒྱལ་མཚན",
    "ཆོས་གྲུབ",
    "བཻ་རོ་ཙ་ན",
    "ཛི་ན་མི་ཏྲ",
    "དཱ་ན་ཤཱི་ལ",
    "སུ་རེནྡྲ་བོ་དྷི",
    "ཤཱི་ལེནྡྲ་བོ་དྷི",
    "པྲཛྙཱ་ཝརྨ",
    "སརྦ་ཛྙཱ་དེ་བ",
    "བནྡེ་ཡེ་ཤེས་སྡེ",
    "བནྡེ་དཔལ་བརྩེགས",
    "བནྡེ་ཆོས་ཉིད་ཚུལ་ཁྲིམས",
]

LATER_TRANSLATORS = [
    "རིན་ཆེན་བཟང་པོ",
    "བློ་ལྡན་ཤེས་རབ",
    "ཉི་མ་གྲགས",
    "པ་ཚབ",
    "ཤོང་སྟོན",
    "འགོས་ལྷས་བཙས",
    "མར་པ",
    "ཆོས་ཀྱི་ཤེས་རབ",
    "དགེ་བའི་བློ་གྲོས",
]

_TOH_TAG = re.compile(r"\{D(\d+[a-z]?)\}")
_FOLIO_TAG = re.compile(r"\[(\d+[ab](?:\.\d+)?)\]")
_INLINE_VAR = re.compile(r"\(([^()]{1,40}),([^()]{1,40})\)")
_ARCHAIC_RE = re.compile(
    r"མྱི་|མྱིག|མྱེད|མྱིང|དའི་|སྩོགས|བཀའ་སྩལད|གྱིད|འཚལད|པགས|བགྱིད|སླད་དུ|གདའ་|ལགས་སོ|བདག་ཅག|བཀའ་མཆིད"
)
_DEBATE_RE = re.compile(
    r"གལ་ཏེ་|ཞེ་ན།|ཐལ་བར་འགྱུར|རྟགས་མ་གྲུབ|ཁྱབ་པ་|འགལ་བ་|གཏན་ཚིགས|ཚད་མ་|རྗེས་སུ་དཔག་|མངོན་སུམ་|སྐྱོན་མེད་|སྨྲས་པ|རྩོད་པ"
)
_MANTRA_RE = re.compile(
    r"ཨོཾ|ཧཱུྃ|སྭཱ་ཧཱ|ཕཊ|ཏདྱ་ཐཱ|ན་མཿ|ན་མོ|དྷཱ་ར་ཎཱི|མཎྜལ|དཀྱིལ་འཁོར|སྔགས|གཟུངས|ཕྱག་རྒྱ|བསྐྱེད་རིམ|རྫོགས་རིམ|དབང་བསྐུར|རྡོ་རྗེ་འཆང"
)
_COMM_LEMMA_RE = re.compile(
    r"ཞེས་བྱ་བ་ནི|ཞེས་པ་ནི|ཞེས་གསུངས་པ་ནི|ཞེས་སྨོས་ཏེ|ཞེས་བཤད་པ་ནི|ཞེས་སྨྲས་པ་ནི|ཞེས་གསུངས་སོ"
)
_TIB_SYL = re.compile(r"[\u0f40-\u0fbc]+")


def _norm_skt(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[^a-z]", "", s)


def load_84000_translation_status() -> tuple[set[str], set[str]]:
    tree_path = RAW / "84000" / "data-tei-tree.txt"
    translated: set[str] = set()
    placeholders: set[str] = set()
    for line in tree_path.read_text(encoding="utf-8").splitlines():
        m = re.search(r"toh(\d+)(?:-\d+)?", line.lower())
        if not m:
            continue
        toh = f"D{m.group(1)}"
        if "/translations/" in line or "/publications/" in line:
            translated.add(toh)
        elif "/placeholders/" in line:
            placeholders.add(toh)
    return translated, placeholders


def load_84000_rdf_metadata() -> dict[str, dict]:
    rdf_dir = RAW / "84000" / "data-rdf"
    out: dict[str, dict] = {}
    ns = {
        "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
        "skos": "http://www.w3.org/2004/02/skos/core#",
        "bdo": "http://purl.bdrc.io/ontology/core/",
        "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    }
    for p in sorted(rdf_dir.glob("toh*.rdf")):
        m = re.match(r"toh(\d+)(?:-\d+)?\.rdf$", p.name)
        if not m:
            continue
        toh = f"D{m.group(1)}"
        if toh in out:
            continue
        try:
            root = etree.parse(str(p)).getroot()
        except Exception:
            continue
        titles_en, titles_bo, titles_skt = [], [], []
        for el in root.xpath(".//skos:prefLabel | .//rdfs:label", namespaces=ns):
            lang = (el.get("{http://www.w3.org/XML/1998/namespace}lang") or "").lower()
            txt = (el.text or "").strip()
            if not txt:
                continue
            if lang == "en":
                titles_en.append(txt)
            elif lang.startswith("bo"):
                titles_bo.append(txt)
            elif lang.startswith("sa"):
                titles_skt.append(txt)
        out[toh] = {
            "title_en": titles_en[0] if titles_en else None,
            "title_bo_rdf": titles_bo[0] if titles_bo else None,
            "title_skt_rdf": titles_skt[0] if titles_skt else None,
        }
    return out


def load_dm_translated_skt() -> set[str]:
    p = RAW / "catalogs" / "dm-english.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    works = data if isinstance(data, list) else data.get("works", data.get("entries", []))
    out: set[str] = set()
    for row in works:
        if isinstance(row, dict):
            w = row.get("w") or row.get("work") or row.get("title") or ""
            n = _norm_skt(w)
            if len(n) >= 6:
                out.add(n)
    return out


def parse_pedurma_durchen() -> dict[str, list[dict]]:
    """Parse Pedurma P000791 Durchen.yml spans + base/v*.txt into clean comparative notes per Toh work_id."""
    ped_dir = RAW / "pedurma-tengyur"
    by_work: dict[str, list[dict]] = defaultdict(list)
    if not ped_dir.exists():
        return {}
    for dur_path in sorted((ped_dir / "layers").glob("v*/Durchen.yml")):
        vol = dur_path.parent.name
        base_path = ped_dir / "base" / f"{vol}.txt"
        if not base_path.exists():
            continue
        base_txt = base_path.read_text(encoding="utf-8", errors="replace")
        yml_lines = dur_path.read_text(encoding="utf-8", errors="replace").splitlines()
        cur_work = None
        cur_start = None
        cur_end = None
        spans: list[tuple[str, int, int]] = []
        for line in yml_lines:
            m_w = re.match(r"\s+work_id:\s*(D\d+[a-z]?)\s*$", line)
            m_s = re.match(r"\s+start:\s*(\d+)\s*$", line)
            m_e = re.match(r"\s+end:\s*(\d+)\s*$", line)
            if m_w:
                cur_work = m_w.group(1)
            elif m_s:
                cur_start = int(m_s.group(1))
            elif m_e:
                cur_end = int(m_e.group(1))
                if cur_work and cur_start is not None:
                    spans.append((cur_work, cur_start, cur_end))
                    cur_start = cur_end = None
        for wid, s0, s1 in spans:
            raw_chunk = unicodedata.normalize("NFC", base_txt[s0:s1])
            # Extract individual numbered comparative notes with edition sigla པེ / སྣར / ཅོ / སྡེ
            # Format typically: "<num> «པེ» «སྣར» ... «སྡེ» ..." or "<num> པེ། ... སྣར། ..."
            notes = []
            # Clean stray OCR control chars
            cleaned = re.sub(r"[\ufeff\r]+", "", raw_chunk)
            # Split by note numbers (Tibetan or Arabic numerals followed by space/punctuation)
            parts = re.split(r"(?=\b[0-9]{1,3}\s|(?<=\s)[༠-༩]{1,3}[\s།\.])", cleaned)
            for part in parts:
                p_str = re.sub(r"\s+", " ", part).strip()
                if len(p_str) < 8 or len(p_str) > 260:
                    continue
                # Must contain at least one canonical edition siglum (པེ, སྣར, ཅོ, སྡེ)
                if not re.search(r"པེ|སྣར|ཅོ|སྡེ", p_str):
                    continue
                # Must be mostly valid Tibetan + edition punctuation (filter heavy OCR garbage)
                tib_chars = len(re.findall(r"[\u0f00-\u0fff]", p_str))
                if tib_chars < 6 or tib_chars / max(1, len(p_str)) < 0.55:
                    continue
                notes.append({"vol": vol, "text": p_str})
            if notes:
                by_work[wid].extend(notes)
    return dict(by_work)


def _verse_ratio(text: str) -> float:
    """Estimate fraction of shad-delimited units that are 7/9/11-syllable metered Tibetan verse."""
    # Strip folio tags and brackets first
    clean = _FOLIO_TAG.sub(" ", text)
    clean = re.sub(r"\{[^}]+\}", " ", clean).replace("#", "")
    segs = [s.strip() for s in re.split(r"[།༎༔]+", clean) if s.strip()]
    if len(segs) < 6:
        return 0.0
    sample = segs[:120]
    metered = 0
    for s in sample:
        n = len(_TIB_SYL.findall(s))
        if n in (7, 9, 11):
            metered += 1
    return round(metered / len(sample), 3)


def _extract_titles_and_colophon(text: str) -> tuple[str | None, str | None, str, list[str], str]:
    head = _FOLIO_TAG.sub(" ", text[:2500]).replace("#", "")
    head = re.sub(r"\{[^}]+\}", " ", head)
    head = re.sub(r"\s+", " ", head)
    m_skt = re.search(r"རྒྱ་གར་སྐད་དུ[།\s]+([^།]{3,160})།", head)
    m_bo = re.search(r"བོད་སྐད་དུ[།\s]+([^།]{3,160})།", head)
    title_skt = m_skt.group(1).strip() if m_skt else None
    title_bo = m_bo.group(1).strip() if m_bo else None

    tail = _FOLIO_TAG.sub(" ", text[-2500:]).replace("#", "")
    tail = re.sub(r"\{[^}]+\}", " ", tail)
    tail = re.sub(r"\s+", " ", tail)

    translators = []
    for tr in IMPERIAL_TRANSLATORS + LATER_TRANSLATORS:
        if tr in tail:
            translators.append(tr)
    has_imp = any(tr in tail for tr in IMPERIAL_TRANSLATORS)
    has_lat = any(tr in tail for tr in LATER_TRANSLATORS)
    if has_imp and not has_lat:
        era = "snga_dar_imperial"
    elif has_lat:
        era = "phyi_dar_classical"
    elif has_imp:
        era = "snga_dar_revised"
    else:
        era = "canonical_unspecified"
    return title_bo, title_skt, tail[-400:], translators, era


def scan_corpus(
    translated_84000: set[str],
    placeholder_84000: set[str],
    rdf_meta: dict[str, dict],
    dm_skt: set[str],
    pedurma_notes: dict[str, list[dict]],
) -> dict[str, dict]:
    works: dict[str, dict] = {}
    collections = [
        ("Derge Kangyur", RAW / "derge-kangyur" / "text", KANGYUR_STRATUM),
        ("Derge Tengyur", RAW / "derge-tengyur" / "text", TENGYUR_STRATUM),
    ]
    for coll_name, text_dir, sec_map in collections:
        if not text_dir.exists():
            continue
        for fpath in sorted(text_dir.glob("*.txt")):
            bn = fpath.name
            parts = bn.split("_")
            vol_num = parts[0]
            sec_bo = parts[1] if len(parts) >= 2 else ""
            stratum = sec_map.get(sec_bo, "B03-mahayana-sutra" if "Kangyur" in coll_name else "B08-pramana-sutra-comm")
            raw_text = unicodedata.normalize("NFC", fpath.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff"))
            matches = list(_TOH_TAG.finditer(raw_text))
            if not matches:
                continue
            for idx, m in enumerate(matches):
                toh_id = f"D{m.group(1)}"
                start = m.start()
                end = matches[idx + 1].start() if idx + 1 < len(matches) else len(raw_text)
                body = raw_text[start:end]
                # Skip tiny stub/duplicate sub-markers
                clean_syls = len(_TIB_SYL.findall(body))
                if clean_syls < 250:
                    continue
                # If a Toh spans multiple volumes, keep the larger segment or first substantial one
                if toh_id in works and works[toh_id]["syllables"] >= clean_syls:
                    continue

                folios = _FOLIO_TAG.findall(body)
                title_bo, title_skt, colophon_tail, translators, era = _extract_titles_and_colophon(body)
                rm = rdf_meta.get(toh_id, {})

                # Determine en_translation flag (exact Bingenheimer analogue)
                base_toh = re.match(r"D\d+", toh_id).group(0)
                if toh_id in translated_84000 or base_toh in translated_84000 or base_toh in KNOWN_TRANSLATED_TENGYUR_TOH:
                    en_flag = "found"
                elif rm.get("title_skt_rdf") and _norm_skt(rm["title_skt_rdf"]) in dm_skt:
                    en_flag = "found"
                elif toh_id in placeholder_84000 or base_toh in placeholder_84000:
                    en_flag = "not_found"
                else:
                    en_flag = "not_found"

                inline_vars = len(_INLINE_VAR.findall(body))
                p_notes = pedurma_notes.get(toh_id) or pedurma_notes.get(base_toh) or []
                archaic_cnt = len(_ARCHAIC_RE.findall(body))
                debate_cnt = len(_DEBATE_RE.findall(body))
                mantra_cnt = len(_MANTRA_RE.findall(body))
                comm_cnt = len(_COMM_LEMMA_RE.findall(body))
                v_ratio = _verse_ratio(body)

                works[toh_id] = {
                    "toh_id": toh_id,
                    "collection": coll_name,
                    "volume": vol_num,
                    "section_bo": sec_bo,
                    "stratum": stratum,
                    "inferred_school": STRATUM_SCHOOL.get(stratum, "Classical Tibetan Buddhist"),
                    "file": str(fpath.relative_to(REPO)),
                    "char_start": start,
                    "char_end": end,
                    "syllables": clean_syls,
                    "folio_start": folios[0] if folios else None,
                    "folio_end": folios[-1] if folios else None,
                    "title_bo": title_bo or rm.get("title_bo_rdf"),
                    "title_skt": title_skt or rm.get("title_skt_rdf"),
                    "title_en": rm.get("title_en"),
                    "translators": translators,
                    "era": era,
                    "en_translation": en_flag,
                    "inline_variant_count": inline_vars,
                    "pedurma_note_count": len(p_notes),
                    "archaic_per_1k_syl": round(1000 * archaic_cnt / max(1, clean_syls), 2),
                    "debate_per_1k_syl": round(1000 * debate_cnt / max(1, clean_syls), 2),
                    "mantra_per_1k_syl": round(1000 * mantra_cnt / max(1, clean_syls), 2),
                    "comm_lemma_per_1k_syl": round(1000 * comm_cnt / max(1, clean_syls), 2),
                    "verse_ratio": v_ratio,
                }
    return works


def main() -> int:
    PROC.mkdir(parents=True, exist_ok=True)
    translated_84000, placeholder_84000 = load_84000_translation_status()
    rdf_meta = load_84000_rdf_metadata()
    dm_skt = load_dm_translated_skt()
    pedurma_notes = parse_pedurma_durchen()

    print(f"84000 translated={len(translated_84000)}, placeholders={len(placeholder_84000)}, rdf={len(rdf_meta)}, dm_skt={len(dm_skt)}")
    print(f"Pedurma Durchen parsed: {len(pedurma_notes)} works, {sum(len(v) for v in pedurma_notes.values())} comparative notes")

    works = scan_corpus(translated_84000, placeholder_84000, rdf_meta, dm_skt, pedurma_notes)

    (PROC / "pedurma_durchen.json").write_text(json.dumps(pedurma_notes, ensure_ascii=False, indent=1), encoding="utf-8")
    (PROC / "works_bo.json").write_text(json.dumps(works, ensure_ascii=False, indent=1), encoding="utf-8")

    by_strat = Counter((w["stratum"], w["en_translation"]) for w in works.values())
    print(f"\nIndexed {len(works)} substantial Derge works (>=250 syls):")
    for strat in sorted({w["stratum"] for w in works.values()}):
        nf = by_strat[(strat, "not_found")]
        fd = by_strat[(strat, "found")]
        print(f"  {strat:28s}: not_found={nf:4d}  found={fd:4d}")
    print(f"Works with inline (a,b) variants: {sum(1 for w in works.values() if w['inline_variant_count'] > 0)}")
    print(f"Works with Pedurma Durchen notes: {sum(1 for w in works.values() if w['pedurma_note_count'] > 0)}")
    print(f"Works with imperial era translators: {sum(1 for w in works.values() if w['era'] == 'snga_dar_imperial')}")
    print(f"Works with verse_ratio >= 0.55: {sum(1 for w in works.values() if w['verse_ratio'] >= 0.55)}")
    print(f"Works with debate_per_1k >= 6.0: {sum(1 for w in works.values() if w['debate_per_1k_syl'] >= 6.0)}")
    print(f"Works with comm_lemma_per_1k >= 3.0: {sum(1 for w in works.values() if w['comm_lemma_per_1k_syl'] >= 3.0)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
