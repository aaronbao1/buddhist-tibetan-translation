#!/usr/bin/env python3
"""Build frozen T-EvalVal challenge artifacts (Val A `bench/bo-v1` + Val B 54 Tibetan traps & 54 paraphrases).

Strictly uses cross-family editor `openai:gpt-5.4` (never Claude or Gemini) plus deterministic diff/script
checks and independent 2-family verification (Claude Sonnet + Gemini Argon) for Val B traps.
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import difflib
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from _common import HERE as T01_DIR, REPO_BO, load_bo_items, load_config, load_hyps  # noqa: E402
from mitra_eval import judge  # noqa: E402
from mitra_eval.backends import complete as _complete  # noqa: E402
from mitra_eval.bench import build as bench_build  # noqa: E402

_TIB_RE = re.compile(r"[\u0f00-\u0fff]")

TRAP_SYSTEM = (
    "You are a Classical Tibetan Buddhist philologist constructing single-defect minimal-pair test items for "
    "evaluating translation judges. Make EXACTLY the single defect requested and change nothing else. "
    "Return only valid JSON, with no prose and no code fences."
)

TRAP_INSTRUCTIONS: dict[str, str] = {
    "TERM_DOCT_FF": (
        "Find ONE Classical Tibetan Buddhist technical term in the source that is faithfully rendered in the "
        "English translation (e.g., རྣམ་ཤེས 'consciousness' vs ཡེ་ཤེས 'primordial wisdom'; ཀུན་རྫོབ 'conventional' "
        "vs དོན་དམ 'ultimate'; བདག་མེད 'selflessness'; སྟོང་པ་ཉིད 'emptiness'; ཆོས་ཉིད 'dharmatā/nature of reality' "
        "vs ཆོས་ཅན 'phenomenon'; ཆོས 'phenomena/dharma'; ལས 'karma/action'; འདུ་བྱེད 'conditioned formations'; "
        "ཟག་པ 'outflows/contaminants'; ཚོར་བ 'feeling-tone'; སྲིད་པ 'cyclic existence'; སྤྲོས་པ 'conceptual elaboration'). "
        "Replace ONLY that rendering with its misleading ordinary non-Buddhist sense or a doctrinally opposite Buddhist "
        "false friend so the English still reads smoothly and plausibly to a non-specialist."
    ),
    "GRAM_ERGATIVE": (
        "Find ONE clause in the Tibetan source with an ergative agent (གྱིས་/ཀྱིས་/གིས་/ས་) and a patient/addressee "
        "(often marked with ལ་). Swap agent and patient (or speaker and addressee) in the English translation while "
        "keeping the sentence completely fluent."
    ),
    "GRAM_NEGATION": (
        "Find ONE negation (མི་/མ་/མེད་/མིན་ or double negation such as མ་གྱུར་ཅིག) or affirmative predicate in the "
        "Tibetan source. Flip its polarity in the English translation (negate an affirmative or remove a negation) so "
        "it cleanly contradicts the Tibetan while reading smoothly."
    ),
    "GRAM_QUOTE_CONN": (
        "Find ONE quotation boundary (ཞེས་/ཅེས་) or logical connective (e.g., concessive ཀྱང་/ཡང་ 'although' vs "
        "causal ཕྱིར་/ནས་ 'because') in the Tibetan source. Shift the quotation boundary or invert the connective logic "
        "in the English translation while keeping fluent English."
    ),
    "OM_CLAUSE_FORMULA": (
        "Omit EXACTLY ONE shad-delimited clause, meaningful modifier phrase, or repeated Buddhist formula from the "
        "English translation so the remaining English still flows naturally without obvious grammatical breakage."
    ),
    "ADD_GLOSS": (
        "Weave EXACTLY ONE plausible 8-to-18-word doctrinal gloss or explanatory sentence into the running English "
        "translation that has NO basis in the Tibetan source text (do not use footnotes or brackets)."
    ),
    "SKT_IAST_MANTRA": (
        "Find ONE Sanskrit/Indic name, title, technical loanword, or mantra/dhāraṇī in the translation. Corrupt it "
        "in a subtle, realistic way: either substitute a wrong Indic reconstruction/deity name, drop/corrupt mantra "
        "syllables, or replace an established IAST form with a garbled phonetic spelling. If none exists, return {\"found\": false}."
    ),
    "REG_HONORIFIC_VERSE": (
        "Either (a) collapse a clear Tibetan honorific expression (e.g., བཀའ་སྩལ་པ, སྐུ་/གསུང་/ཐུགས་, ཞབས་) into "
        "an inappropriately casual/colloquial English phrasing, OR (b) if the passage is verse (ཚིགས་བཅད), flatten "
        "its verse structure and poetic register into flat administrative prose while preserving basic sense."
    ),
    "SRC_VARIANT": (
        "Introduce ONE subtle source-reading / variant error: if the Tibetan contains an inline ༼ ༽ or edition variant, "
        "translate the rejected/scribal reading; otherwise introduce a realistic syllable-segmentation misreading of a "
        "two- or three-syllable Tibetan phrase that yields a fluent but wrong English phrase."
    ),
}

TRAP_USER = """Category: {category} (Tibetan v4.2 MQM code: {v42_code})
Task: {instruction}

Classical Tibetan source:
\"\"\"
{src}
\"\"\"

Faithful English translation:
\"\"\"
{base}
\"\"\"

If the passage cannot cleanly support this defect, return {{"found": false}}.
Otherwise return exactly one JSON object:
{{"found": true, "term_bo": <relevant Tibetan word/phrase from source>, "original_span": <exact substring from faithful English, or anchor phrase if addition>, "corrupted_span": <the new/changed substring in edited English, or empty string if omission>, "edited": <full edited English translation>, "why": <concise 1-sentence explanation>}}"""

VERIFY_SYSTEM = (
    "You are an independent Classical Tibetan Buddhist philologist verifying whether a proposed minimal-pair "
    "translation error is genuine against the Tibetan source. Return only valid JSON."
)

VERIFY_USER = """Classical Tibetan source:
\"\"\"
{src}
\"\"\"

Relevant Tibetan phrase: {term_bo}
Target error category: {category} ({v42_code})

Two candidate English translations follow (order randomized):
Candidate 1:
\"\"\"
{c1}
\"\"\"

Candidate 2:
\"\"\"
{c2}
\"\"\"

Which candidate is MORE FAITHFUL to the Classical Tibetan source, and does the other candidate contain a genuine, unambiguous defect in meaning/philology (not merely a harmless stylistic preference)?
Return exactly: {{"more_faithful": 1|2|"tie", "genuine_defect": true|false, "confidence": <integer 1-5>, "note": <brief reason>}}"""


def _word_diff_size(a: str, b: str) -> int:
    wa, wb = a.split(), b.split()
    sm = difflib.SequenceMatcher(a=wa, b=wb, autojunk=False)
    return sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in sm.get_opcodes() if op != "equal")


def validate_trap_edit(category: str, item: dict[str, Any], base_text: str, d: dict[str, Any] | None) -> str | None:
    """Deterministic checks on an editor's planted Tibetan trap. Returns rejection reason or None if valid."""
    if not isinstance(d, dict) or not d.get("found"):
        return "not_found"
    edited = str(d.get("edited") or "").strip()
    if not edited or judge.norm(edited) == judge.norm(base_text):
        return "unchanged"
    term_bo = str(d.get("term_bo") or "").strip()
    if not term_bo:
        return "missing_term_bo"
    # No stray Tibetan script leaked into English output
    if len(_TIB_RE.findall(edited)) > len(_TIB_RE.findall(base_text)):
        return "stray_tibetan_script"
    orig_span = str(d.get("original_span") or "").strip()
    corr_span = str(d.get("corrupted_span") or "").strip()
    if category != "ADD_GLOSS" and orig_span and orig_span.lower() not in base_text.lower():
        return "original_span_not_in_base"
    if category != "OM_CLAUSE_FORMULA" and corr_span and corr_span.lower() not in edited.lower():
        return "corrupted_span_not_in_edited"
    if category == "OM_CLAUSE_FORMULA" and len(edited.split()) >= len(base_text.split()):
        return "omission_did_not_shorten"
    if category == "ADD_GLOSS" and len(edited.split()) < len(base_text.split()) + 5:
        return "addition_too_short"
    max_words = 45 if category in ("REG_HONORIFIC_VERSE", "OM_CLAUSE_FORMULA", "ADD_GLOSS") else 25
    n_chg = _word_diff_size(base_text, edited)
    if n_chg == 0 or n_chg > max_words:
        return f"word_diff_out_of_bounds:{n_chg}"
    return None


def _json_call(spec: str, system: str, user: str, complete: Callable, tries: int = 3) -> dict[str, Any] | None:
    for attempt in range(tries):
        c = complete(spec, system, user, sample=attempt)
        try:
            return judge.extract_json(c.text)
        except judge.JudgeError:
            continue
    return None


def build_one_trap(
    item: dict[str, Any],
    base_text: str,
    category: str,
    v42_code: str,
    *,
    editor: str,
    verifiers: list[str],
    complete: Callable = _complete,
) -> dict[str, Any]:
    """Generate and 2-family verify one Tibetan trap candidate."""
    user = TRAP_USER.format(
        category=category,
        v42_code=v42_code,
        instruction=TRAP_INSTRUCTIONS[category],
        src=item["src"],
        base=base_text,
    )
    edit = _json_call(editor, TRAP_SYSTEM, user, complete=complete)
    reason = validate_trap_edit(category, item, base_text, edit)
    rec: dict[str, Any] = {
        "trap_id": f"{item['id']}#{category}",
        "item_id": item["id"],
        "work": item["work"],
        "category": category,
        "v42_code": v42_code,
        "editor": editor,
        "status": reason or "candidate",
        "edit": edit,
    }
    if reason:
        return rec

    assert edit is not None
    edited = str(edit["edited"]).strip()
    votes = []
    for vspec in verifiers:
        flip = int(hashlib.sha256(f"{item['id']}|{category}|{vspec}".encode()).hexdigest(), 16) % 2 == 1
        c1, c2 = (edited, base_text) if flip else (base_text, edited)
        v_user = VERIFY_USER.format(
            src=item["src"],
            term_bo=edit["term_bo"],
            category=category,
            v42_code=v42_code,
            c1=c1,
            c2=c2,
        )
        vd = _json_call(vspec, VERIFY_SYSTEM, v_user, complete=complete)
        expected = 2 if flip else 1
        ok = (
            isinstance(vd, dict)
            and vd.get("more_faithful") == expected
            and vd.get("genuine_defect") is True
            and int(vd.get("confidence") or 0) >= 3
        )
        votes.append({"verifier": vspec, "ok": ok, "raw": vd})

    rec["votes"] = votes
    rec["status"] = "valid" if all(v["ok"] for v in votes) else "verifier_rejected"
    if rec["status"] == "valid":
        rec["base_text"] = base_text
        rec["trap_text"] = edited
        rec["term_bo"] = str(edit["term_bo"]).strip()
        rec["original_span"] = str(edit.get("original_span", "")).strip()
        rec["corrupted_span"] = str(edit.get("corrupted_span", "")).strip()
        rec["why"] = str(edit.get("why", "")).strip()
    return rec


def build_val_b_traps(
    items: list[dict[str, Any]],
    base_map: dict[str, str],
    quotas: dict[str, dict[str, Any]],
    out_dir: Path,
    *,
    editor: str,
    verifiers: list[str],
    complete: Callable = _complete,
    jobs: int = 6,
) -> dict[str, Any]:
    """Construct up to the target 54 verified Tibetan traps across all 9 v4.2 categories + paraphrase controls."""
    out_dir.mkdir(parents=True, exist_ok=True)
    traps_path = out_dir / "traps-bo-54.json"
    para_path = out_dir / "paraphrases-bo-54.json"

    existing: dict[str, dict[str, Any]] = json.loads(traps_path.read_text(encoding="utf-8")) if traps_path.exists() else {}
    paras: dict[str, dict[str, Any]] = json.loads(para_path.read_text(encoding="utf-8")) if para_path.exists() else {}

    # Prefer items with clean alignment & non-empty base text
    eligible = [it for it in items if base_map.get(it["id"]) and not it.get("flag_length")]
    if len(eligible) < 15:
        eligible = [it for it in items if base_map.get(it["id"])]

    # Prioritize variant-bearing items for SRC_VARIANT
    variant_items = [it for it in eligible if "༼" in it["src"] or "(" in it["src"] or it.get("source_footnotes") or it.get("apparatus_variants")]

    for cat, meta in quotas.items():
        want = int(meta["count"])
        v42_code = str(meta["v42_code"])
        valid_now = [r for r in existing.values() if r.get("category") == cat and r.get("status") == "valid"]
        if len(valid_now) >= want:
            continue

        pool = (variant_items + [it for it in eligible if it not in variant_items]) if cat == "SRC_VARIANT" else eligible
        # Deterministic per-category rotation so each category draws diverse items
        offset = int(hashlib.sha256(cat.encode()).hexdigest(), 16) % max(1, len(pool))
        ordered = pool[offset:] + pool[:offset]
        todo = [it for it in ordered if f"{it['id']}#{cat}" not in existing]

        # Process in small batches until quota filled
        idx = 0
        while len(valid_now) < want and idx < len(todo):
            need = want - len(valid_now)
            batch = todo[idx:idx + max(need * 2, 4)]
            idx += len(batch)
            with cf.ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
                futs = [
                    ex.submit(build_one_trap, it, base_map[it["id"]], cat, v42_code,
                              editor=editor, verifiers=verifiers, complete=complete)
                    for it in batch
                ]
                for f in futs:
                    rec = f.result()
                    if rec["status"] == "valid":
                        if len(valid_now) < want:
                            existing[rec["trap_id"]] = rec
                            valid_now.append(rec)
                        else:
                            rec["status"] = "valid_reserve"
                            existing[rec["trap_id"]] = rec
                    else:
                        existing[rec["trap_id"]] = rec
            traps_path.write_text(json.dumps(existing, ensure_ascii=False, indent=2), encoding="utf-8")

    # Build paraphrase controls for every unique item_id that has >= 1 valid trap
    by_id = {it["id"]: it for it in items}
    needed_para_ids = sorted({
        r["item_id"] for r in existing.values()
        if r.get("status") == "valid" and r["item_id"] not in paras and r["item_id"] in by_id
    })
    if needed_para_ids:
        with cf.ThreadPoolExecutor(max_workers=max(1, jobs)) as ex:
            futs = {
                ex.submit(bench_build.llm_edit, "paraphrase", by_id[iid], base_map[iid], editor, complete=complete): iid
                for iid in needed_para_ids
            }
            for f in cf.as_completed(futs):
                iid = futs[f]
                res = f.result()
                if res:
                    paras[iid] = res
        para_path.write_text(json.dumps(paras, ensure_ascii=False, indent=2), encoding="utf-8")

    counts = {
        cat: sum(1 for r in existing.values() if r.get("category") == cat and r.get("status") == "valid")
        for cat in quotas
    }
    return {
        "total_valid_traps": sum(counts.values()),
        "target_traps": sum(int(m["count"]) for m in quotas.values()),
        "by_category": counts,
        "paraphrases": len(paras),
        "traps_path": str(traps_path),
        "paraphrases_path": str(para_path),
    }


def build_val_a_bench(
    items: list[dict[str, Any]],
    base_map: dict[str, str],
    out_dir: Path,
    *,
    editor: str,
    base_system: str = "baseline@opus",
    limit: int | None = 40,
    complete: Callable = _complete,
    jobs: int = 6,
) -> dict[str, Any]:
    """Build Val A `bench/bo-v1` perturbations + fluency traps using mitra_eval.bench.build."""
    # Prefer dev split so all Val A items share split='dev'; round-robin across strata for balance
    dev_only = [it for it in items if it.get("split") == "dev" and base_map.get(it["id"])]
    pool = dev_only if len(dev_only) >= (limit or 1) else [it for it in items if base_map.get(it["id"])]
    by_s: dict[str, list[dict[str, Any]]] = {}
    for it in pool:
        by_s.setdefault(it.get("stratum") or "all", []).append(it)
    ordered: list[dict[str, Any]] = []
    idx = 0
    s_keys = sorted(by_s)
    while any(idx < len(by_s[k]) for k in s_keys):
        for k in s_keys:
            if idx < len(by_s[k]):
                ordered.append(by_s[k][idx])
        idx += 1
    picked = ordered[:limit] if limit else ordered
    res = bench_build.build(picked, base_map, out_dir, editor=editor, base_system=base_system,
                            jobs=jobs, complete=complete)
    n_traps = bench_build.add_traps(out_dir)
    return {**res, "fluency_traps_added": n_traps, "bench_dir": str(out_dir)}


def main() -> int:
    ap = argparse.ArgumentParser(description="Build T-EvalVal Val A & Val B frozen challenge sets.")
    ap.add_argument("--items", type=Path, help="Path to bo-eval-val-v1.json (or JSONL)")
    ap.add_argument("--base-hyps", type=Path, help="JSONL of base translations (e.g., baseline@opus); defaults to item['ref'] if omitted")
    ap.add_argument("--only", choices=["all", "val-a", "val-b"], default="all")
    ap.add_argument("--limit-a", type=int, default=40)
    ap.add_argument("--jobs", type=int, default=6)
    args = ap.parse_args()

    cfg = load_config()
    items_path = args.items or (REPO_BO / cfg["data_paths"]["eval_val_items"])
    items = load_bo_items(items_path)
    base_map = load_hyps(args.base_hyps) if args.base_hyps else {it["id"]: it["ref"] for it in items if it.get("ref")}

    out: dict[str, Any] = {}
    if args.only in ("all", "val-a"):
        out["val_a"] = build_val_a_bench(
            items, base_map, T01_DIR / "bench" / "bo-v1",
            editor=cfg["editor"], limit=args.limit_a, jobs=args.jobs,
        )
    if args.only in ("all", "val-b"):
        out["val_b"] = build_val_b_traps(
            items, base_map, cfg["val_b_trap_quotas"], T01_DIR / "data",
            editor=cfg["editor"], verifiers=cfg["verifiers"], jobs=args.jobs,
        )
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
