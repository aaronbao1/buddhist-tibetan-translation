#!/usr/bin/env python3
"""Build all 4 frozen, work-disjoint Classical Tibetan (`bo`) translation & evaluation benchmarks
plus the end-to-end Arm B v4.2 full-document `.docx` showcase:

  1. `data/processed/mitra-bo-wd.json`        Work-disjoint reference-backed split from MITRA bo2en.tsv
     `data/manifests/mitra-bo-wd-splits.json` (test=64 [16x4], dev=40 [10x4], val=24 [6x4], pool=rest;
                                              BOM-stripped, title/colophon-crossing filtered, 6-gram clustered).
  2. `data/processed/bo-eval-val-v1.json`     Judge validation pool strictly from mitra-bo dev+val ONLY
     `data/manifests/bo-eval-val-v1-splits.json` (64 items: 40 dev + 24 val; 0 overlap with test/gen/hard).
  3. `data/processed/bo-hard-v1.json`         Hard 6-stratum unseen canonical benchmark (n=60 = 10x6 H1-H6,
     `data/manifests/bo-hard-v1-splits.json`  seed 20261201, 0 work & 0 6-gram overlap with all other splits).
     `data/manifests/bo-hard-v1-excluded-works.json`
  4. `data/processed/bo-gen-v1.json`          General unseen canonical benchmark (n=96 = 8 strata x 12
     `data/manifests/bo-gen-v1-splits.json`   unseen `not_found` works; includes deterministic `core64` flag).
  5. `data/processed/v42_doc_showcase/`       2 complete short unseen Derge Tengyur works (~12-20 chunks each,
                                              `not_found`, WITH real Pedurma Durchen footnotes) for full
                                              end-to-end Arm B v4.2 `.docx` + ledger + work-file delivery.
  6. `data/eval-sets.json`                    Master Tibetan dataset registry (mirrors Chinese eval-sets.json).

Usage:
  python3 translation/scripts/build_benchmarks.py
"""

from __future__ import annotations

import hashlib
import json
import random
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RAW = REPO / "data" / "raw"
PROC = REPO / "data" / "processed"
MANIFESTS = REPO / "data" / "manifests"

SEED_MITRA = 20261201
SEED_HARD = 20261201
SEED_GEN = 20261202

_FOLIO_RE = re.compile(r"\[(\d+[ab](?:\.\d+)?)\]")
_TOH_RE = re.compile(r"\{D\d+[a-z]?\}")
_INLINE_VAR_RE = re.compile(r"\(([^()]{1,40}),([^()]{1,40})\)")
_TIB_SYL_RE = re.compile(r"[\u0f40-\u0fbc]+")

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
    r"([^།༎]{4,120}?)(ཞེས་བྱ་བ་ནི|ཞེས་པ་ནི|ཞེས་གསུངས་པ་ནི|ཞེས་སྨོས་ཏེ|ཞེས་བཤད་པ་ནི|ཞེས་སྨྲས་པ་ནི)"
)
_TITLE_COLOPHON_GUARD = re.compile(r"རྒྱ་གར་སྐད་དུ|བོད་སྐད་དུ|རྫོགས་སོ|རྫོགས་སྷོ|བསྒྱུར་ཅིང་ཞུས་ཏེ་གཏན་ལ་ཕབ")

GEN_STRATA = [
    "B01-vinaya",
    "B02-prajnaparamita",
    "B03-mahayana-sutra",
    "B04-tantra-dharani",
    "B05-madhyamaka",
    "B06-yogacara-cittamatra",
    "B07-abhidharma",
    "B08-pramana-sutra-comm",
]

# ---------------------------------------------------------------------------
# Tibetan Unicode normalization, syllable extraction & shad segmentation
# ---------------------------------------------------------------------------


def norm_bo(text: str) -> str:
    s = unicodedata.normalize("NFC", text).replace("\ufeff", "").replace("\u0f0c", "\u0f0b")
    s = re.sub(r"[ \t]+", " ", s)
    return s.strip()


def syls_of(text: str) -> list[str]:
    return _TIB_SYL_RE.findall(norm_bo(text))


def ngrams_of(text: str, k: int = 6) -> set[tuple[str, ...]]:
    s = syls_of(text)
    if len(s) < k:
        return set()
    return {tuple(s[i : i + k]) for i in range(len(s) - k + 1)}


def sixgrams_of(text: str) -> set[tuple[str, ...]]:
    return ngrams_of(text, 6)


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def parse_work_sentences(work_meta: dict) -> list[dict]:
    """Parse one Derge work segment into ordered shad-delimited Tibetan sentences/clauses,
    preserving folio lineheads, inline `(r1,r2)` -> `༼r2༽` variants, and clean body text."""
    fpath = REPO / work_meta["file"]
    raw_file = unicodedata.normalize("NFC", fpath.read_text(encoding="utf-8", errors="replace").lstrip("\ufeff"))
    seg_raw = raw_file[work_meta["char_start"] : work_meta["char_end"]]

    # Walk line-by-line tracking folio markers `[14a.1]`
    toh_id = work_meta["toh_id"]
    cur_folio = work_meta.get("folio_start") or "1a.1"
    # Build stream of (text_piece, folio)
    pieces: list[tuple[str, str]] = []
    for raw_line in seg_raw.splitlines():
        m_f = _FOLIO_RE.search(raw_line)
        if m_f:
            cur_folio = m_f.group(1)
        clean_line = _FOLIO_RE.sub("", raw_line)
        clean_line = _TOH_RE.sub("", clean_line).replace("#", "").replace("\ufeff", "")
        clean_line = clean_line.replace("\u0f0c", "\u0f0b").strip()
        if not clean_line:
            continue
        pieces.append((clean_line, cur_folio))

    if not pieces:
        return []

    # Concatenate into continuous string while tracking char_idx -> folio
    full_chunks: list[str] = []
    folio_map: list[tuple[int, int, str]] = []
    pos = 0
    for txt, fol in pieces:
        if pos > 0:
            # Join Tibetan lines seamlessly (if prev ends with tsheg/shad/space, add space only after shad)
            prev_ch = full_chunks[-1][-1] if full_chunks and full_chunks[-1] else ""
            sep = " " if prev_ch in ("།", "༎", "༔", " ") else ""
            if sep:
                full_chunks.append(sep)
                pos += len(sep)
        start = pos
        full_chunks.append(txt)
        pos += len(txt)
        folio_map.append((start, pos, fol))
    full_text = "".join(full_chunks)

    def folio_at(idx: int) -> str:
        # Binary search in folio_map
        lo, hi = 0, len(folio_map) - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            a, b, f = folio_map[mid]
            if a <= idx < b:
                return f
            if idx < a:
                hi = mid - 1
            else:
                lo = mid + 1
        return folio_map[-1][2] if folio_map else cur_folio

    # Split into shad-delimited clauses/sentences (respecting double-shad, ter-shad, or single-shad + space;
    # never split inside parentheses `(a,b)`).
    sents: list[dict] = []
    cur_start = 0
    in_paren = 0
    i = 0
    n = len(full_text)
    while i < n:
        ch = full_text[i]
        if ch == "(":
            in_paren += 1
        elif ch == ")":
            in_paren = max(0, in_paren - 1)
        elif in_paren == 0 and ch in ("།", "༎", "༔", "༏", "༐", "༑"):
            # Consume consecutive shads and spaces
            j = i
            while j < n and full_text[j] in ("།", "༎", "༔", "༏", "༐", "༑", " "):
                j += 1
            raw_sent = full_text[cur_start:j].strip()
            if raw_sent:
                sents.append(_build_sent_rec(raw_sent, toh_id, folio_at(cur_start), folio_at(max(cur_start, j - 1))))
            cur_start = j
            i = j
            continue
        i += 1
    tail = full_text[cur_start:].strip()
    if tail:
        sents.append(_build_sent_rec(tail, toh_id, folio_at(cur_start), folio_at(n - 1)))

    # Merge ultra-tiny orphaned punctuation/1-syllable fragments into neighbor (unless verse)
    merged: list[dict] = []
    for s in sents:
        if s["syl_count"] == 0:
            continue
        if merged and s["syl_count"] <= 2 and merged[-1]["syl_count"] < 25 and not _TITLE_COLOPHON_GUARD.search(s["text"]):
            prev = merged[-1]
            comb_raw = prev["raw"] + " " + s["raw"]
            merged[-1] = _build_sent_rec(comb_raw, toh_id, prev["folio_start"], s["folio_end"])
        else:
            merged.append(s)
    return merged


def _build_sent_rec(raw_sent: str, toh_id: str, f0: str, f1: str) -> dict:
    """Convert raw Esukhia sentence (with `(r1,r2)`) into clean body text, v4.2 `༼r2༽` annotated text,
    and structured `inline_variants` list."""
    variants: list[dict] = []
    clean_parts: list[str] = []
    annot_parts: list[str] = []
    last = 0
    for m in _INLINE_VAR_RE.finditer(raw_sent):
        before = raw_sent[last : m.start()]
        clean_parts.append(before)
        annot_parts.append(before)
        r1 = norm_bo(m.group(1))
        r2 = norm_bo(m.group(2))
        syl_idx = len(_TIB_SYL_RE.findall("".join(clean_parts)))
        clean_parts.append(r1)
        annot_parts.append(f"{r1}༼{r2}༽" if r2 else r1)
        if r1 != r2 and (r1 or r2):
            variants.append({"body": r1, "inline": r2, "syllable_idx": syl_idx})
        last = m.end()
    clean_parts.append(raw_sent[last:])
    annot_parts.append(raw_sent[last:])

    clean_text = norm_bo("".join(clean_parts))
    annot_text = norm_bo("".join(annot_parts))
    # Strip any unbalanced stray parentheses left by source typos
    clean_text = clean_text.replace("(", "").replace(")", "")
    syls = _TIB_SYL_RE.findall(clean_text)
    return {
        "raw": raw_sent,
        "text": clean_text,
        "annotated": annot_text,
        "variants": variants,
        "syl_count": len(syls),
        "folio_start": f0,
        "folio_end": f1,
        "lh0": f"{toh_id}_f{f0}",
        "lh1": f"{toh_id}_f{f1}",
        "is_title_or_colophon": bool(_TITLE_COLOPHON_GUARD.search(clean_text)),
        "is_verse_line": len(syls) in (7, 9, 11),
    }


def build_prev_chunks(prev_sents: list[dict], target_syls: int = 150) -> list[str]:
    """Group preceding sentences into up to 2 contiguous ~150-syllable Tibetan body chunks (for v4.2 Gemini `c`)."""
    if not prev_sents:
        return []
    chunks: list[str] = []
    cur: list[str] = []
    cur_syl = 0
    for s in reversed(prev_sents):
        if s["is_title_or_colophon"]:
            break
        cur.append(s["text"])
        cur_syl += s["syl_count"]
        if cur_syl >= target_syls:
            chunks.append(" ".join(reversed(cur)))
            cur = []
            cur_syl = 0
            if len(chunks) == 2:
                break
    if cur and len(chunks) < 2:
        chunks.append(" ".join(reversed(cur)))
    return list(reversed(chunks))


def build_outline_heading(w: dict, fol: str | None) -> str:
    title = w.get("title_bo") or w.get("title_en") or w["toh_id"]
    sec = w.get("section_bo") or w.get("stratum") or ""
    f_part = f" (f. {fol})" if fol else ""
    return f"{w['toh_id']} {sec} — {title}{f_part}".strip()


def make_canonical_item(
    *,
    item_id: str,
    split: str,
    hard_stratum: str | None,
    w: dict,
    sents: list[dict],
    i0: int,
    i1: int,
    form: str,
    punctuation: str,
    in_verse: bool,
    source_footnotes: list[dict] | None = None,
    extra: dict | None = None,
) -> dict:
    chunk_sents = sents[i0:i1]
    prev_pool = [s for s in sents[:i0] if not s["is_title_or_colophon"]]
    next_pool = [s for s in sents[i1:] if not s["is_title_or_colophon"]]
    ctx_prev = [s["text"] for s in prev_pool[-10:]]
    ctx_next = [s["text"] for s in next_pool[:5]]
    ctx_prev_chunks = build_prev_chunks(prev_pool[-24:], target_syls=150)

    # Aggregate inline variants with chunk-relative syllable offsets
    inline_vars: list[dict] = []
    syl_offset = 0
    for s in chunk_sents:
        for v in s["variants"]:
            inline_vars.append({
                "body": v["body"],
                "inline": v["inline"],
                "syllable_idx": syl_offset + v["syllable_idx"],
            })
        syl_offset += s["syl_count"]

    lineheads = []
    for s in chunk_sents:
        for lh in (s["lh0"], s["lh1"]):
            if not lineheads or lineheads[-1] != lh:
                lineheads.append(lh)

    surrounding_verse = any(
        s["is_verse_line"] for s in sents[max(0, i0 - 4) : min(len(sents), i1 + 4)]
    )

    rec = {
        "id": item_id,
        "lang": "bo",
        "work": w["toh_id"],
        "group": w["toh_id"],
        "split": split,
        "stratum": w["stratum"],
        "hard_stratum": hard_stratum,
        "src": [s["text"] for s in chunk_sents],
        "src_annotated": [s["annotated"] for s in chunk_sents],
        "ctx_prev_src": ctx_prev,
        "ctx_next_src": ctx_next,
        "ctx_prev_chunks": ctx_prev_chunks,
        "outline_heading": build_outline_heading(w, chunk_sents[0]["folio_start"]),
        "lineheads": lineheads,
        "inline_variants": inline_vars,
        "source_footnotes": source_footnotes or [],
        "work_metadata": {
            "title": w.get("title_bo") or w.get("title_en") or w["toh_id"],
            "title_skt": w.get("title_skt"),
            "title_en": w.get("title_en"),
            "byline": ", ".join(w.get("translators") or []) or None,
            "era": w.get("era") or "canonical_unspecified",
            "collection": w["collection"],
            "toh_id": w["toh_id"],
            "stratum": w["stratum"],
            "inferred_school": w["inferred_school"],
            "form": form,
            "punctuation": punctuation,
            "in_verse": bool(in_verse),
            "surrounding_in_verse": bool(surrounding_verse),
        },
        "en_translation": w["en_translation"],
    }
    if extra:
        rec.update(extra)
    return rec


def pick_chunk_window(
    sents: list[dict],
    rng: random.Random,
    *,
    forbidden_6grams: set[tuple[str, ...]],
    min_syls: int = 90,
    max_syls: int = 230,
    target_syls: int = 150,
    min_sents: int = 3,
    max_sents: int = 8,
    min_prev: int = 10,
    min_next: int = 5,
    require_verse: bool = False,
    scorer=None,
    min_score: int = 1,
) -> tuple[int, int, int] | None:
    """Pick a clean chunk window `(i0, i1, score)` inside `sents` with >=min_prev preceding,
    >=min_next following, no title/colophon inside chunk, and 0 6-gram overlap with forbidden_6grams."""
    n = len(sents)
    if n < min_prev + min_sents + min_next + 4:
        return None
    # Skip opening title block and closing colophon
    lo = max(min_prev + 2, int(n * 0.08))
    hi = min(n - min_next - min_sents - 2, int(n * 0.92))
    if hi <= lo:
        return None

    # Sample up to 60 candidate start positions deterministically
    cands = list(range(lo, hi))
    if len(cands) > 60:
        cands = rng.sample(cands, 60)
    else:
        rng.shuffle(cands)

    best: tuple[int, int, int] | None = None
    for i0 in cands:
        # Check preceding non-title count
        prev_ok = sum(1 for s in sents[max(0, i0 - 16) : i0] if not s["is_title_or_colophon"])
        if prev_ok < min_prev:
            continue
        # Grow chunk from i0 to target_syls
        cur_syl = 0
        i1 = i0
        bad = False
        while i1 < n - min_next and (i1 - i0) < max_sents:
            s = sents[i1]
            if s["is_title_or_colophon"]:
                bad = True
                break
            if require_verse and not s["is_verse_line"]:
                bad = True
                break
            cur_syl += s["syl_count"]
            i1 += 1
            if require_verse:
                if (i1 - i0) in (4, 6, 8) and cur_syl >= 48:
                    if (i1 - i0) >= 6 or cur_syl >= 70:
                        break
            else:
                if cur_syl >= target_syls and (i1 - i0) >= min_sents:
                    break
        if bad:
            continue
        k = i1 - i0
        if require_verse:
            if k < 4 or k > 8 or not (36 <= cur_syl <= 140):
                continue
        else:
            if k < min_sents or k > max_sents or not (min_syls <= cur_syl <= max_syls):
                continue
        next_ok = sum(1 for s in sents[i1 : min(n, i1 + 10)] if not s["is_title_or_colophon"])
        if next_ok < min_next:
            continue

        joined = " ".join(s["text"] for s in sents[i0:i1])
        if sixgrams_of(joined) & forbidden_6grams:
            continue

        sc = scorer(sents[i0:i1], joined) if scorer else 1
        if sc < min_score:
            continue
        if best is None or sc > best[2]:
            best = (i0, i1, sc)
            if scorer is None or sc >= 6:
                return best
    return best


# ---------------------------------------------------------------------------
# 1. Build `mitra-bo-wd` & `bo-eval-val-v1` (strictly work-disjoint via 6-gram clustering)
# ---------------------------------------------------------------------------


def build_mitra_bo_wd() -> tuple[dict, dict, set[tuple[str, ...]]]:
    tsv_path = RAW / "mitra-mt-eval" / "mitra-parallel" / "bo2en.tsv"
    raw_lines = tsv_path.read_text(encoding="utf-8").splitlines()
    header = raw_lines[0].split("\t")
    assert header == ["subset", "package_id", "bo", "en"], header

    # Group all 400 packages
    all_pkgs: dict[str, dict] = {}
    all_mitra_6grams: set[tuple[str, ...]] = set()
    for line in raw_lines[1:]:
        if not line.strip():
            continue
        sub, pkg_id, bo_raw, en_raw = line.split("\t")
        bo = norm_bo(bo_raw)
        en = unicodedata.normalize("NFC", en_raw).replace("\ufeff", "").strip()
        all_mitra_6grams |= sixgrams_of(bo)
        d = all_pkgs.setdefault(pkg_id, {"package_id": pkg_id, "subset": sub, "pairs": []})
        d["pairs"].append((bo, en))

    # Hygiene filter: exclude packages with <8 pairs or title/colophon boundary crossing
    clean_pkgs: list[dict] = []
    excluded_hygiene: list[dict] = []
    for pkg_id, d in sorted(all_pkgs.items()):
        pairs = d["pairs"]
        full_bo = " ".join(b for b, _ in pairs)
        if len(pairs) < 8:
            excluded_hygiene.append({"package_id": pkg_id, "reason": f"short:{len(pairs)}"})
            continue
        if _TITLE_COLOPHON_GUARD.search(full_bo):
            excluded_hygiene.append({"package_id": pkg_id, "reason": "title_or_colophon_boundary"})
            continue
        clean_pkgs.append(d)

    # Cluster clean packages into work clusters using rare Tibetan 8-grams (2 <= df <= 4) so
    # stock canonical opening formulas ("Thus have I heard...") do not falsely merge unrelated sūtras,
    # while multi-package excerpts from the same work stay strictly in one cluster.
    df8: Counter[tuple[str, ...]] = Counter()
    pkg_8grams: dict[str, set[tuple[str, ...]]] = {}
    for d in clean_pkgs:
        pid = d["package_id"]
        g8 = ngrams_of(" ".join(b for b, _ in d["pairs"]), 8)
        pkg_8grams[pid] = g8
        for g in g8:
            df8[g] += 1

    parent = {d["package_id"]: d["package_id"] for d in clean_pkgs}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    gram_owner: dict[tuple[str, ...], str] = {}
    for d in clean_pkgs:
        pid = d["package_id"]
        for g in pkg_8grams[pid]:
            if df8[g] > 4:
                continue
            if g in gram_owner:
                union(pid, gram_owner[g])
            else:
                gram_owner[g] = pid

    clusters_by_root: dict[str, list[dict]] = defaultdict(list)
    for d in clean_pkgs:
        clusters_by_root[find(d["package_id"])].append(d)

    # Assign entire clusters to splits per subset: test=16, dev=10, val=6, pool=rest.
    # Also enforce STRICT 0 raw 6-gram overlap on scored `src` (B-half) across splits (test vs dev vs val)!
    rng = random.Random(SEED_MITRA)
    subset_clusters: dict[str, list[tuple[str, list[dict]]]] = defaultdict(list)
    for root, members in sorted(clusters_by_root.items()):
        sub = Counter(m["subset"] for m in members).most_common(1)[0][0]
        subset_clusters[sub].append((root, members))

    SUBSET_SCHOOL = {
        "84000": "Canonical Kangyur / Tengyur (84000)",
        "Khyentse_Vision_Project": "Indigenous Nyingma / Rimé (KVP)",
        "Lotsawa_House": "Indigenous Tibetan Liturgical & Commentarial (Lotsawa House)",
        "Tsadra_Foundation": "Indigenous Tibetan Scholastic Treatise (Tsadra)",
    }
    SUBSET_COLL = {
        "84000": "Derge Kangyur/Tengyur (84000)",
        "Khyentse_Vision_Project": "Indigenous",
        "Lotsawa_House": "Indigenous",
        "Tsadra_Foundation": "Indigenous",
    }

    split_items: dict[str, list[dict]] = {"test": [], "dev": [], "val": [], "pool": []}
    split_src_6grams: dict[str, set[tuple[str, ...]]] = {"test": set(), "dev": set(), "val": set()}

    for sub in sorted(subset_clusters.keys()):
        clist = list(subset_clusters[sub])
        rng.shuffle(clist)
        used_cidx: set[int] = set()
        for sname, need in (("test", 16), ("dev", 10), ("val", 6)):
            other_6g = set().union(*(v for k, v in split_src_6grams.items() if k != sname))
            got = 0
            for ci, (root, members) in enumerate(clist):
                if got >= need:
                    break
                if ci in used_cidx:
                    continue
                sub_members = [m for m in members if m["subset"] == sub]
                if not sub_members:
                    continue
                # Pick a member whose B-half `src` has 0 6-gram overlap with other splits
                ordered_m = sorted(sub_members, key=lambda m: len(syls_of(" ".join(b for b, _ in m["pairs"][5:]))))
                chosen = None
                for cand in ordered_m:
                    b_grams = sixgrams_of(" ".join(b for b, _ in cand["pairs"][5:]))
                    if not (b_grams & other_6g):
                        chosen = cand
                        break
                if chosen is None:
                    continue
                used_cidx.add(ci)
                split_src_6grams[sname] |= sixgrams_of(" ".join(b for b, _ in chosen["pairs"][5:]))
                split_items[sname].append(_make_mitra_item(chosen, root, sname, SUBSET_COLL[sub], SUBSET_SCHOOL[sub]))
                got += 1
            assert got == need, f"Insufficient work-disjoint clusters for {sub}/{sname}: got {got}/{need}"
        for ci, (root, members) in enumerate(clist):
            if ci in used_cidx:
                continue
            for m in members:
                split_items["pool"].append(_make_mitra_item(m, root, "pool", SUBSET_COLL[m["subset"]], SUBSET_SCHOOL[m["subset"]]))

    for k in split_items:
        split_items[k].sort(key=lambda x: x["id"])

    mitra_doc = {
        "name": "mitra-bo-wd",
        "lang": "bo",
        "seed": SEED_MITRA,
        "source_file": str(tsv_path.relative_to(REPO)),
        "source_sha256": hashlib.sha256(tsv_path.read_bytes()).hexdigest(),
        "counts": {k: len(v) for k, v in split_items.items()},
        "items": split_items["test"],
        "dev": split_items["dev"],
        "val": split_items["val"],
        "pool": split_items["pool"],
    }

    eval_val_items = sorted(split_items["dev"] + split_items["val"], key=lambda x: (x["split"], x["id"]))
    eval_val_doc = {
        "name": "bo-eval-val-v1",
        "lang": "bo",
        "seed": SEED_MITRA,
        "description": "Strict dev+val work-disjoint Tibetan judge-validation pool (0 overlap with mitra-bo-wd test, bo-gen-v1, bo-hard-v1).",
        "counts": {"total": len(eval_val_items), "dev": len(split_items["dev"]), "val": len(split_items["val"])},
        "items": eval_val_items,
    }

    # Save manifests
    MANIFESTS.mkdir(parents=True, exist_ok=True)
    mitra_path = PROC / "mitra-bo-wd.json"
    eval_val_path = PROC / "bo-eval-val-v1.json"
    mitra_path.write_text(json.dumps(mitra_doc, ensure_ascii=False, indent=1), encoding="utf-8")
    eval_val_path.write_text(json.dumps(eval_val_doc, ensure_ascii=False, indent=1), encoding="utf-8")

    mitra_manifest = {
        "mitra-bo-wd": {
            "seed": SEED_MITRA,
            "dataset_file": str(mitra_path.relative_to(REPO)),
            "dataset_sha256": hashlib.sha256(mitra_path.read_bytes()).hexdigest(),
            "source_sha256": mitra_doc["source_sha256"],
            "hygiene_excluded_count": len(excluded_hygiene),
            "hygiene_excluded": excluded_hygiene,
            "total_work_clusters": len(clusters_by_root),
            "counts": mitra_doc["counts"],
            "test_by_collection": dict(Counter(x["stratum"] for x in split_items["test"])),
            "splits": {
                k: [{"id": x["id"], "group": x["group"], "stratum": x["stratum"], "src_sha256": sha16("\n".join(x["src"]))} for x in split_items[k]]
                for k in ("test", "dev", "val")
            },
        }
    }
    (MANIFESTS / "mitra-bo-wd-splits.json").write_text(json.dumps(mitra_manifest, ensure_ascii=False, indent=1), encoding="utf-8")

    ev_manifest = {
        "bo-eval-val-v1": {
            "seed": SEED_MITRA,
            "dataset_file": str(eval_val_path.relative_to(REPO)),
            "dataset_sha256": hashlib.sha256(eval_val_path.read_bytes()).hexdigest(),
            "counts": eval_val_doc["counts"],
            "by_collection": dict(Counter(x["stratum"] for x in eval_val_items)),
            "items": [{"id": x["id"], "group": x["group"], "split": x["split"], "stratum": x["stratum"], "src_sha256": sha16("\n".join(x["src"]))} for x in eval_val_items],
        }
    }
    (MANIFESTS / "bo-eval-val-v1-splits.json").write_text(json.dumps(ev_manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Built mitra-bo-wd: {mitra_doc['counts']} (excluded {len(excluded_hygiene)} hygiene pkgs, {len(clusters_by_root)} work clusters)")
    print(f"Built bo-eval-val-v1: {eval_val_doc['counts']}")
    # Return 6-grams of all scored mitra-bo-wd items (test + dev + val `src`) for strict 0-overlap enforcement
    scored_mitra_6grams: set[tuple[str, ...]] = set()
    for sname in ("test", "dev", "val"):
        for it in split_items[sname]:
            scored_mitra_6grams |= sixgrams_of(" ".join(it["src"]))
    return mitra_doc, eval_val_doc, scored_mitra_6grams


def _make_mitra_item(pkg: dict, cluster_root: str, split_name: str, collection: str, school: str) -> dict:
    pairs = pkg["pairs"]
    a, b = pairs[:5], pairs[5:]
    src = [x for x, _ in b]
    ref = [y for _, y in b]
    ctx_prev = [x for x, _ in a]
    # Build 1 preceding chunk from A-half for v4.2 Gemini `c`
    ctx_prev_chunks = [" ".join(ctx_prev)] if ctx_prev else []
    sub = pkg["subset"]
    in_v = sum(1 for s in src if len(syls_of(s)) in (7, 9, 11)) >= max(3, len(src) // 2 + 1)
    return {
        "id": f"bo_mitra:{pkg['package_id']}:B",
        "lang": "bo",
        "work": f"cluster:{cluster_root}",
        "group": f"cluster:{cluster_root}",
        "package_id": pkg["package_id"],
        "split": split_name,
        "stratum": sub,
        "hard_stratum": None,
        "src": src,
        "src_annotated": list(src),
        "ctx_prev_src": ctx_prev,
        "ctx_next_src": [],
        "ctx_prev_chunks": ctx_prev_chunks,
        "outline_heading": f"{sub} — {pkg['package_id']}",
        "lineheads": [f"{pkg['package_id']}_s{i}" for i in range(5, len(pairs))],
        "inline_variants": [],
        "source_footnotes": [],
        "work_metadata": {
            "title": pkg["package_id"],
            "title_skt": None,
            "title_en": None,
            "byline": sub,
            "era": "canonical_unspecified" if sub == "84000" else "indigenous",
            "collection": collection,
            "toh_id": None,
            "stratum": sub,
            "inferred_school": school,
            "form": "verse" if in_v else "prose",
            "punctuation": "verse_shad" if in_v else "standard_shad",
            "in_verse": in_v,
            "surrounding_in_verse": in_v,
        },
        "en_translation": "found",
        "ref": ref,
    }


# ---------------------------------------------------------------------------
# 2. Build `v42_doc_showcase` (2 complete short unseen Tengyur works with Pedurma Durchen!)
# ---------------------------------------------------------------------------


def build_v42_doc_showcase(
    works: dict[str, dict],
    pedurma_notes: dict[str, list[dict]],
    forbidden_6grams: set[tuple[str, ...]],
) -> tuple[list[dict], set[str]]:
    out_dir = PROC / "v42_doc_showcase"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Pick 2 short unseen (`not_found`) Derge Tengyur works (1,600..3,600 syls, ~11-24 chunks each)
    # WITH real Pedurma Durchen comparative notes (and prefer Madhyamaka/Stotra/Yogacara prose+verse diversity!)
    cands = []
    for wid, w in sorted(works.items()):
        if w["collection"] != "Derge Tengyur" or w["en_translation"] != "not_found":
            continue
        if w["pedurma_note_count"] < 4:
            continue
        if not (1200 <= w["syllables"] <= 4200):
            continue
        cands.append(w)

    # Prefer 1 scholastic prose commentary (B08/B05/B06/B07) first, then verse/stotra (B09), both ~10-28 chunks
    cands.sort(key=lambda w: (0 if w["stratum"] in ("B05-madhyamaka", "B06-yogacara-cittamatra", "B07-abhidharma", "B08-pramana-sutra-comm") else 1, -w["pedurma_note_count"], w["toh_id"]))

    chosen_docs: list[dict] = []
    used_works: set[str] = set()

    for w in cands:
        if len(chosen_docs) >= 2:
            break
        sents = parse_work_sentences(w)
        if not sents:
            continue
        full_bo = " ".join(s["text"] for s in sents)
        if sixgrams_of(full_bo) & forbidden_6grams:
            continue
        # Sequentially chunk the entire work into ~150-syllable v4.2 chunks
        pnotes = pedurma_notes.get(w["toh_id"], [])
        chunks = _chunk_full_document_v42(w, sents, pnotes)
        if not (10 <= len(chunks) <= 28):
            continue
        doc_obj = {
            "name": f"v42_showcase_{w['toh_id']}",
            "toh_id": w["toh_id"],
            "lang": "bo",
            "title_bo": w.get("title_bo"),
            "title_skt": w.get("title_skt"),
            "collection": w["collection"],
            "stratum": w["stratum"],
            "en_translation": w["en_translation"],
            "total_syllables": w["syllables"],
            "pedurma_notes_total": len(pnotes),
            "chunk_count": len(chunks),
            "chunks": chunks,
        }
        out_path = out_dir / f"{w['toh_id']}.json"
        out_path.write_text(json.dumps(doc_obj, ensure_ascii=False, indent=1), encoding="utf-8")
        chosen_docs.append({
            "toh_id": w["toh_id"],
            "file": str(out_path.relative_to(REPO)),
            "sha256": hashlib.sha256(out_path.read_bytes()).hexdigest(),
            "stratum": w["stratum"],
            "title_bo": w.get("title_bo"),
            "chunk_count": len(chunks),
            "syllables": w["syllables"],
            "pedurma_notes_attached": sum(len(c["source_footnotes"]) for c in chunks),
        })
        used_works.add(w["toh_id"])
        forbidden_6grams |= sixgrams_of(full_bo)

    (out_dir / "manifest.json").write_text(json.dumps({"docs": chosen_docs}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Built v42_doc_showcase: {[(d['toh_id'], d['stratum'], d['chunk_count'], d['pedurma_notes_attached']) for d in chosen_docs]}")
    return chosen_docs, used_works


def _chunk_full_document_v42(w: dict, sents: list[dict], pnotes: list[dict]) -> list[dict]:
    """Chunk an entire work sequentially into v4.2 §1.2 ~150-syllable chunks, never splitting title/colophon,
    and attaching Pedurma Durchen comparative notes proportionally (or by lemma match) across chunks."""
    chunks: list[dict] = []
    n = len(sents)
    i = 0
    chunk_idx = 0
    while i < n:
        cur_syl = 0
        j = i
        # Keep title block intact if at start
        if i == 0 and sents[0]["is_title_or_colophon"]:
            while j < n and (sents[j]["is_title_or_colophon"] or cur_syl < 120):
                cur_syl += sents[j]["syl_count"]
                j += 1
                if cur_syl >= 160 and not sents[j - 1]["is_title_or_colophon"]:
                    break
        else:
            while j < n:
                cur_syl += sents[j]["syl_count"]
                j += 1
                if cur_syl >= 145:
                    break
            # If only a tiny colophon/tail remains (<75 syls), absorb it so colophon isn't orphaned
            rem_syl = sum(s["syl_count"] for s in sents[j:])
            if 0 < rem_syl < 75:
                j = n

        chunk_idx += 1
        chunk_text = " ".join(s["text"] for s in sents[i:j])
        # Match Pedurma notes whose Tibetan words overlap this chunk (fallback: distribute evenly)
        matched_fns: list[dict] = []
        chunk_syls = set(syls_of(chunk_text))
        for ni, pn in enumerate(pnotes):
            nsyls = [x for x in syls_of(pn["text"]) if x not in ("པེ", "སྣར", "ཅོ", "སྡེ", "ལས", "ནི", "དང", "པ", "བ")]
            overlap = [x for x in nsyls if x in chunk_syls]
            if len(overlap) >= 2 and len(matched_fns) < 3:
                matched_fns.append({
                    "id": f"ped_{w['toh_id']}_{chunk_idx}_{len(matched_fns)+1}",
                    "anchor_syllable_idx": 0,
                    "text": pn["text"],
                    "kind": "variant",
                    "source": f"Pedurma_P000791_{pn['vol']}",
                })

        in_v = sum(1 for s in sents[i:j] if s["is_verse_line"]) >= max(3, (j - i) // 2 + 1)
        item = make_canonical_item(
            item_id=f"bo_v42doc:{w['toh_id']}:c{chunk_idx:03d}",
            split="v42-doc-showcase",
            hard_stratum=None,
            w=w,
            sents=sents,
            i0=i,
            i1=j,
            form="verse" if in_v else "prose",
            punctuation="verse_shad" if in_v else "standard_shad",
            in_verse=in_v,
            source_footnotes=matched_fns,
            extra={"chunk_index": chunk_idx},
        )
        chunks.append(item)
        i = j
    return chunks


# ---------------------------------------------------------------------------
# 3. Build `bo-hard-v1` (n=60 = 10 x 6 hard strata H1-H6)
# ---------------------------------------------------------------------------


def _attach_pedurma_footnotes(w: dict, chunk_sents: list[dict], pnotes: list[dict], max_notes: int = 3) -> list[dict]:
    chunk_text = " ".join(s["text"] for s in chunk_sents)
    chunk_syls = syls_of(chunk_text)
    chunk_syl_set = set(chunk_syls)
    scored: list[tuple[int, int, dict]] = []
    for idx, pn in enumerate(pnotes):
        nsyls = [x for x in syls_of(pn["text"]) if x not in ("པེ", "སྣར", "ཅོ", "སྡེ", "ལས", "ནི", "དང", "པ", "བ", "གི", "གྱི", "ཀྱི", "རྣམས")]
        hits = [x for x in nsyls if x in chunk_syl_set]
        if len(hits) >= 2:
            # Find first hit syllable offset in chunk
            anchor = next((k for k, s in enumerate(chunk_syls) if s in set(hits)), 0)
            scored.append((len(hits), anchor, pn))
    scored.sort(key=lambda t: (-t[0], t[1]))
    out = []
    seen_txt = set()
    for _score, anchor, pn in scored:
        if pn["text"] in seen_txt:
            continue
        seen_txt.add(pn["text"])
        out.append({
            "id": f"ped_{w['toh_id']}_fn{len(out)+1}",
            "anchor_syllable_idx": anchor,
            "text": pn["text"],
            "kind": "variant",
            "source": f"Pedurma_P000791_{pn['vol']}",
        })
        if len(out) >= max_notes:
            break
    return out


def build_bo_hard_v1(
    works: dict[str, dict],
    pedurma_notes: dict[str, list[dict]],
    used_works: set[str],
    forbidden_6grams: set[tuple[str, ...]],
) -> tuple[dict, set[str]]:
    rng = random.Random(SEED_HARD)
    items: list[dict] = []
    hard_works: set[str] = set()
    abhidharma_used = 0  # Keep <=3 Abhidharma works so B07 still has >=12 for bo-gen-v1!

    def eligible(w: dict) -> bool:
        if w["toh_id"] in used_works or w["toh_id"] in hard_works:
            return False
        if w["en_translation"] != "not_found":
            return False
        if w["stratum"] == "B07-abhidharma" and abhidharma_used >= 3:
            return False
        return True

    def take_work(item: dict, w: dict) -> None:
        nonlocal abhidharma_used
        items.append(item)
        hard_works.add(w["toh_id"])
        if w["stratum"] == "B07-abhidharma":
            abhidharma_used += 1
        forbidden_6grams.update(sixgrams_of(" ".join(item["src"])))

    # --- H1: Archaic / Early Imperial (`snga dar`) & Dunhuang-linked translations (n=10) ---
    h1_cands = [
        w for w in works.values()
        if eligible(w) and w["era"] == "snga_dar_imperial" and w["archaic_per_1k_syl"] >= 1.5 and w["syllables"] >= 900
    ]
    h1_cands.sort(key=lambda w: (-w["archaic_per_1k_syl"], w["toh_id"]))
    h1_got = 0
    for w in h1_cands:
        if h1_got >= 10:
            break
        if not eligible(w):
            continue
        sents = parse_work_sentences(w)
        picked = pick_chunk_window(
            sents, rng, forbidden_6grams=forbidden_6grams,
            scorer=lambda cs, j: len(_ARCHAIC_RE.findall(j)), min_score=1,
        )
        if not picked:
            continue
        i0, i1, sc = picked
        it = make_canonical_item(
            item_id=f"bo_hard:H1:{w['toh_id']}:f{sents[i0]['folio_start']}",
            split="bo-hard-v1", hard_stratum="H1-archaic-imperial",
            w=w, sents=sents, i0=i0, i1=i1,
            form="prose", punctuation="sparse_archaic", in_verse=False,
            extra={"archaic_hits": sc},
        )
        take_work(it, w)
        h1_got += 1

    # --- H2: Scholastic Debate (Pramāṇa / Abhidharma / Madhyamaka logical debate, n=10) ---
    h2_cands = [
        w for w in works.values()
        if eligible(w) and w["stratum"] in ("B08-pramana-sutra-comm", "B07-abhidharma", "B05-madhyamaka", "B06-yogacara-cittamatra")
        and w["debate_per_1k_syl"] >= 6.0 and w["syllables"] >= 1500
    ]
    h2_cands.sort(key=lambda w: (-w["debate_per_1k_syl"], w["toh_id"]))
    h2_got = 0
    for w in h2_cands:
        if h2_got >= 10:
            break
        if not eligible(w):
            continue
        sents = parse_work_sentences(w)
        picked = pick_chunk_window(
            sents, rng, forbidden_6grams=forbidden_6grams,
            scorer=lambda cs, j: len(_DEBATE_RE.findall(j)), min_score=3,
        )
        if not picked:
            continue
        i0, i1, sc = picked
        it = make_canonical_item(
            item_id=f"bo_hard:H2:{w['toh_id']}:f{sents[i0]['folio_start']}",
            split="bo-hard-v1", hard_stratum="H2-scholastic-debate",
            w=w, sents=sents, i0=i0, i1=i1,
            form="debate", punctuation="standard_shad", in_verse=False,
            extra={"debate_hits": sc},
        )
        take_work(it, w)
        h2_got += 1

    # --- H3: Variant-Rich Critical Apparatus (5 with Esukhia inline `༼ ༽` + 5 with Pedurma Durchen D/P/N/C, n=10) ---
    # Ensures Arm B v4.2 is stress-tested on BOTH inline `༼ ༽` variants AND footnoted Pedurma apparatus!
    h3_inline_cands = [
        w for w in works.values()
        if eligible(w) and w["inline_variant_count"] >= 3 and w["syllables"] >= 1000
    ]
    h3_inline_cands.sort(key=lambda w: (-(1 if w["pedurma_note_count"] > 0 else 0), -w["inline_variant_count"], w["toh_id"]))
    h3_got = 0
    for w in h3_inline_cands:
        if h3_got >= 5:
            break
        if not eligible(w):
            continue
        sents = parse_work_sentences(w)
        pnotes = pedurma_notes.get(w["toh_id"], [])

        def _inline_scorer(cs, _j):
            iv = sum(len(s["variants"]) for s in cs)
            if iv == 0:
                return 0
            pf = len(_attach_pedurma_footnotes(w, cs, pnotes, max_notes=3)) if pnotes else 0
            return iv * 3 + pf * 2

        picked = pick_chunk_window(
            sents, rng, forbidden_6grams=forbidden_6grams,
            scorer=_inline_scorer, min_score=3,
        )
        if not picked:
            continue
        i0, i1, sc = picked
        fns = _attach_pedurma_footnotes(w, sents[i0:i1], pnotes, max_notes=3)
        it = make_canonical_item(
            item_id=f"bo_hard:H3:{w['toh_id']}:f{sents[i0]['folio_start']}",
            split="bo-hard-v1", hard_stratum="H3-variants-apparatus",
            w=w, sents=sents, i0=i0, i1=i1,
            form="prose", punctuation="standard_shad", in_verse=False,
            source_footnotes=fns,
            extra={"apparatus_score": sc},
        )
        take_work(it, w)
        h3_got += 1

    h3_ped_cands = [
        w for w in works.values()
        if eligible(w) and w["pedurma_note_count"] >= 4 and w["syllables"] >= 1000
    ]
    h3_ped_cands.sort(key=lambda w: (-(1 if w["inline_variant_count"] > 0 else 0), -w["pedurma_note_count"], w["toh_id"]))
    for w in h3_ped_cands:
        if h3_got >= 10:
            break
        if not eligible(w):
            continue
        sents = parse_work_sentences(w)
        pnotes = pedurma_notes.get(w["toh_id"], [])

        def _ped_scorer(cs, _j):
            pf = len(_attach_pedurma_footnotes(w, cs, pnotes, max_notes=3)) if pnotes else 0
            iv = sum(len(s["variants"]) for s in cs)
            return pf * 3 + iv * 2

        picked = pick_chunk_window(
            sents, rng, forbidden_6grams=forbidden_6grams,
            scorer=_ped_scorer, min_score=3,
        )
        if not picked:
            continue
        i0, i1, sc = picked
        fns = _attach_pedurma_footnotes(w, sents[i0:i1], pnotes, max_notes=3)
        if not fns:
            continue
        it = make_canonical_item(
            item_id=f"bo_hard:H3:{w['toh_id']}:f{sents[i0]['folio_start']}",
            split="bo-hard-v1", hard_stratum="H3-variants-apparatus",
            w=w, sents=sents, i0=i0, i1=i1,
            form="prose", punctuation="standard_shad", in_verse=False,
            source_footnotes=fns,
            extra={"apparatus_score": sc},
        )
        take_work(it, w)
        h3_got += 1

    # --- H4: Esoteric / Tantra / Sādhana / Mantra (n=10) ---
    h4_cands = [
        w for w in works.values()
        if eligible(w) and w["stratum"] == "B04-tantra-dharani" and w["mantra_per_1k_syl"] >= 8.0 and w["syllables"] >= 1000
    ]
    h4_cands.sort(key=lambda w: (-w["mantra_per_1k_syl"], w["toh_id"]))
    h4_got = 0
    for w in h4_cands:
        if h4_got >= 10:
            break
        if not eligible(w):
            continue
        sents = parse_work_sentences(w)
        picked = pick_chunk_window(
            sents, rng, forbidden_6grams=forbidden_6grams,
            scorer=lambda cs, j: len(_MANTRA_RE.findall(j)) + (3 if ("ཨོཾ" in j or "ཧཱུྃ" in j or "སྭཱ་ཧཱ" in j) else 0),
            min_score=3,
        )
        if not picked:
            continue
        i0, i1, sc = picked
        it = make_canonical_item(
            item_id=f"bo_hard:H4:{w['toh_id']}:f{sents[i0]['folio_start']}",
            split="bo-hard-v1", hard_stratum="H4-esoteric-tantra",
            w=w, sents=sents, i0=i0, i1=i1,
            form="tantra", punctuation="standard_shad", in_verse=False,
            extra={"mantra_hits": sc},
        )
        take_work(it, w)
        h4_got += 1

    # --- H5: Metrical Verse / Gāthā / Stotra / Śāstra Kārikās (n=10) ---
    h5_cands = [
        w for w in works.values()
        if eligible(w) and w["verse_ratio"] >= 0.65 and w["syllables"] >= 600
    ]
    rng.shuffle(h5_cands)
    # Prefer diversity across Stotra/Jataka/Madhyamaka/Tantra/Sutra verse
    h5_cands.sort(key=lambda w: (0 if w["stratum"] in ("B09-stotra-jataka-epistle", "B05-madhyamaka") else 1, -w["verse_ratio"]))
    h5_got = 0
    for w in h5_cands:
        if h5_got >= 10:
            break
        if not eligible(w):
            continue
        sents = parse_work_sentences(w)
        picked = pick_chunk_window(
            sents, rng, forbidden_6grams=forbidden_6grams,
            require_verse=True,
        )
        if not picked:
            continue
        i0, i1, _ = picked
        it = make_canonical_item(
            item_id=f"bo_hard:H5:{w['toh_id']}:f{sents[i0]['folio_start']}",
            split="bo-hard-v1", hard_stratum="H5-verse-gatha",
            w=w, sents=sents, i0=i0, i1=i1,
            form="verse", punctuation="verse_shad", in_verse=True,
        )
        take_work(it, w)
        h5_got += 1

    # --- H6: Root-Text + Commentary Pairs (commentaries quoting root lemmata `ཞེས་བྱ་བ་ནི་...`, n=10) ---
    h6_cands = [
        w for w in works.values()
        if eligible(w) and w["collection"] == "Derge Tengyur" and w["comm_lemma_per_1k_syl"] >= 3.0 and w["syllables"] >= 1500
    ]
    h6_cands.sort(key=lambda w: (-w["comm_lemma_per_1k_syl"], w["toh_id"]))
    h6_got = 0
    for w in h6_cands:
        if h6_got >= 10:
            break
        if not eligible(w):
            continue
        sents = parse_work_sentences(w)
        picked = pick_chunk_window(
            sents, rng, forbidden_6grams=forbidden_6grams,
            scorer=lambda cs, j: len(_COMM_LEMMA_RE.findall(j)), min_score=2,
        )
        if not picked:
            continue
        i0, i1, sc = picked
        joined = " ".join(s["text"] for s in sents[i0:i1])
        lemmata = [norm_bo(m.group(1)) for m in _COMM_LEMMA_RE.finditer(joined)]
        it = make_canonical_item(
            item_id=f"bo_hard:H6:{w['toh_id']}:f{sents[i0]['folio_start']}",
            split="bo-hard-v1", hard_stratum="H6-root-commentary",
            w=w, sents=sents, i0=i0, i1=i1,
            form="commentary", punctuation="standard_shad", in_verse=False,
            extra={
                "commentary_work": w["toh_id"],
                "root_lemmata": lemmata,
                "root_text": " / ".join(lemmata),
                "commentary_text": joined,
            },
        )
        take_work(it, w)
        h6_got += 1

    assert len(items) == 60, f"Expected 60 hard items, got {len(items)} (H1={h1_got}, H2={h2_got}, H3={h3_got}, H4={h4_got}, H5={h5_got}, H6={h6_got})"

    hard_doc = {
        "name": "bo-hard-v1",
        "lang": "bo",
        "split": "hard-v1",
        "seed": SEED_HARD,
        "count": len(items),
        "strata": [
            "H1-archaic-imperial",
            "H2-scholastic-debate",
            "H3-variants-apparatus",
            "H4-esoteric-tantra",
            "H5-verse-gatha",
            "H6-root-commentary",
        ],
        "items": items,
    }
    hard_path = PROC / "bo-hard-v1.json"
    hard_path.write_text(json.dumps(hard_doc, ensure_ascii=False, indent=1), encoding="utf-8")

    manifest = {
        "bo-hard-v1": {
            "seed": SEED_HARD,
            "dataset_file": str(hard_path.relative_to(REPO)),
            "dataset_sha256": hashlib.sha256(hard_path.read_bytes()).hexdigest(),
            "counts": {
                "total": len(items),
                "by_hard_stratum": dict(Counter(x["hard_stratum"] for x in items)),
                "distinct_unseen_works": len(hard_works),
                "not_found": sum(1 for x in items if x["en_translation"] == "not_found"),
                "in_verse": sum(1 for x in items if x["work_metadata"]["in_verse"]),
                "with_inline_variants": sum(1 for x in items if x["inline_variants"]),
                "with_source_footnotes": sum(1 for x in items if x["source_footnotes"]),
                "with_root_commentary": sum(1 for x in items if x.get("root_lemmata")),
            },
            "items": [
                {
                    "id": x["id"],
                    "hard_stratum": x["hard_stratum"],
                    "stratum": x["stratum"],
                    "work": x["work"],
                    "en_translation": x["en_translation"],
                    "in_verse": x["work_metadata"]["in_verse"],
                    "lineheads": [x["lineheads"][0], x["lineheads"][-1]],
                    "src_sha256": sha16("\n".join(x["src"])),
                }
                for x in items
            ],
        }
    }
    (MANIFESTS / "bo-hard-v1-splits.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Built bo-hard-v1: {manifest['bo-hard-v1']['counts']}")
    return hard_doc, hard_works


# ---------------------------------------------------------------------------
# 4. Build `bo-gen-v1` (n=96 = 8 canonical strata x 12 unseen `not_found` works; `core64` flag)
# ---------------------------------------------------------------------------


def build_bo_gen_v1(
    works: dict[str, dict],
    used_works: set[str],
    forbidden_6grams: set[tuple[str, ...]],
) -> tuple[dict, set[str]]:
    rng = random.Random(SEED_GEN)
    items: list[dict] = []
    gen_works: set[str] = set()
    by_strat_counts: dict[str, int] = {}

    for strat in GEN_STRATA:
        cands = [
            w for w in works.values()
            if w["stratum"] == strat
            and w["en_translation"] == "not_found"
            and w["toh_id"] not in used_works
            and w["toh_id"] not in gen_works
            and w["syllables"] >= 600
        ]
        rng.shuffle(cands)
        got_list: list[dict] = []
        for w in cands:
            if len(got_list) >= 12:
                break
            sents = parse_work_sentences(w)
            picked = pick_chunk_window(
                sents, rng, forbidden_6grams=forbidden_6grams,
                min_syls=85, max_syls=235, target_syls=150,
            )
            if not picked:
                continue
            i0, i1, _ = picked
            in_v = sum(1 for s in sents[i0:i1] if s["is_verse_line"]) >= max(3, (i1 - i0) // 2 + 1)
            it = make_canonical_item(
                item_id=f"bo_gen:{strat[:3]}:{w['toh_id']}:f{sents[i0]['folio_start']}",
                split="bo-gen-v1",
                hard_stratum=None,
                w=w,
                sents=sents,
                i0=i0,
                i1=i1,
                form="verse" if in_v else "prose",
                punctuation="verse_shad" if in_v else "standard_shad",
                in_verse=in_v,
                extra={"core64": len(got_list) < 8},
            )
            got_list.append(it)
            gen_works.add(w["toh_id"])
            forbidden_6grams.update(sixgrams_of(" ".join(it["src"])))
        assert len(got_list) == 12, f"Stratum {strat} only filled {len(got_list)}/12 unseen works!"
        items.extend(got_list)
        by_strat_counts[strat] = len(got_list)

    items.sort(key=lambda x: x["id"])
    gen_doc = {
        "name": "bo-gen-v1",
        "lang": "bo",
        "split": "gen-v1",
        "seed": SEED_GEN,
        "count": len(items),
        "core64_count": sum(1 for x in items if x.get("core64")),
        "strata": GEN_STRATA,
        "items": items,
    }
    gen_path = PROC / "bo-gen-v1.json"
    gen_path.write_text(json.dumps(gen_doc, ensure_ascii=False, indent=1), encoding="utf-8")

    manifest = {
        "bo-gen-v1": {
            "seed": SEED_GEN,
            "dataset_file": str(gen_path.relative_to(REPO)),
            "dataset_sha256": hashlib.sha256(gen_path.read_bytes()).hexdigest(),
            "counts": {
                "total": len(items),
                "core64": gen_doc["core64_count"],
                "distinct_unseen_works": len(gen_works),
                "not_found": sum(1 for x in items if x["en_translation"] == "not_found"),
                "by_stratum": by_strat_counts,
            },
            "items": [
                {
                    "id": x["id"],
                    "stratum": x["stratum"],
                    "work": x["work"],
                    "core64": x["core64"],
                    "en_translation": x["en_translation"],
                    "lineheads": [x["lineheads"][0], x["lineheads"][-1]],
                    "src_sha256": sha16("\n".join(x["src"])),
                }
                for x in items
            ],
        }
    }
    (MANIFESTS / "bo-gen-v1-splits.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Built bo-gen-v1: {manifest['bo-gen-v1']['counts']}")
    return gen_doc, gen_works


# ---------------------------------------------------------------------------
# 5. Master Registry (`data/eval-sets.json`) & Excluded-Works List
# ---------------------------------------------------------------------------


def write_master_registry(
    mitra_doc: dict,
    eval_val_doc: dict,
    hard_doc: dict,
    gen_doc: dict,
    showcase_docs: list[dict],
    all_excluded_works: set[str],
) -> None:
    excl_path = MANIFESTS / "bo-hard-v1-excluded-works.json"
    excl_path.write_text(
        json.dumps(
            {
                "description": "All Tibetan canonical Toh works used across bo-gen-v1, bo-hard-v1, and v42_doc_showcase (excluded from any future training/distillation).",
                "count": len(all_excluded_works),
                "works": sorted(all_excluded_works),
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )

    registry = {
        "registry": "tibetan-eval-sets",
        "registry_version": 1,
        "updated": "2026-12-01",
        "language": "bo",
        "description": "Master machine-readable registry of work-disjoint Classical Tibetan translation & evaluation datasets.",
        "datasets": [
            {
                "id": "mitra-bo-wd",
                "title": "Work-disjoint MITRA-parallel Tibetan-English benchmark (4 collections x 16 test)",
                "path": "data/processed/mitra-bo-wd.json",
                "manifest": "data/manifests/mitra-bo-wd-splits.json",
                "role": "reference-backed evaluation (test=64; dev=40, val=24, pool=rest)",
                "counts": mitra_doc["counts"],
            },
            {
                "id": "bo-eval-val-v1",
                "title": "Tibetan judge validation pool (strictly from mitra-bo dev+val ONLY)",
                "path": "data/processed/bo-eval-val-v1.json",
                "manifest": "data/manifests/bo-eval-val-v1-splits.json",
                "role": "zero-circularity judge validation (T-EvalVal: perturbations, T-Traps, natural pairs)",
                "counts": eval_val_doc["counts"],
            },
            {
                "id": "bo-gen-v1",
                "title": "General unseen canonical Derge Kangyur/Tengyur benchmark (8 strata x 12, not_found)",
                "path": "data/processed/bo-gen-v1.json",
                "manifest": "data/manifests/bo-gen-v1-splits.json",
                "role": "sealed general unseen canonical translation evaluation (includes core64 stratified flag)",
                "counts": {"total": gen_doc["count"], "core64": gen_doc["core64_count"]},
            },
            {
                "id": "bo-hard-v1",
                "title": "Hard 6-stratum unseen canonical Tibetan benchmark (H1-H6 x 10, not_found)",
                "path": "data/processed/bo-hard-v1.json",
                "manifest": "data/manifests/bo-hard-v1-splits.json",
                "role": "high-headroom discrimination benchmark across archaic, debate, apparatus, tantra, verse, and root+commentary regimes",
                "counts": {"total": hard_doc["count"], "strata": len(hard_doc["strata"])},
            },
            {
                "id": "v42-doc-showcase",
                "title": "Complete short unseen Derge Tengyur works with Pedurma Durchen footnotes",
                "path": "data/processed/v42_doc_showcase/manifest.json",
                "role": "end-to-end Arm B v4.2 bilingual .docx + ledger + work-file deliverable test",
                "docs": showcase_docs,
            },
            {
                "id": "lexicon-bo-sqlite",
                "title": "Offline Tibetan Buddhist philological lexicon (12 dictionaries, 238k entries, 49 false friends)",
                "path": "data/processed/lexicon_bo/lexicon.sqlite",
                "role": "offline zero-LLM-call evidence arming for J2 evidence-armed-judge",
            },
        ],
    }
    (REPO / "data" / "eval-sets.json").write_text(json.dumps(registry, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    works = json.loads((PROC / "works_bo.json").read_text(encoding="utf-8"))
    pedurma_notes = json.loads((PROC / "pedurma_durchen.json").read_text(encoding="utf-8"))

    mitra_doc, eval_val_doc, forbidden_6grams = build_mitra_bo_wd()
    showcase_docs, showcase_works = build_v42_doc_showcase(works, pedurma_notes, forbidden_6grams)
    hard_doc, hard_works = build_bo_hard_v1(works, pedurma_notes, set(showcase_works), forbidden_6grams)
    gen_doc, gen_works = build_bo_gen_v1(works, showcase_works | hard_works, forbidden_6grams)

    all_excluded = showcase_works | hard_works | gen_works
    write_master_registry(mitra_doc, eval_val_doc, hard_doc, gen_doc, showcase_docs, all_excluded)
    print(f"\nALL 4 BENCHMARKS + V4.2 SHOWCASE + MASTER REGISTRY COMPLETE ({len(all_excluded)} distinct unseen canonical works reserved).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
