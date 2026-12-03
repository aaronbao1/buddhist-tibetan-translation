#!/usr/bin/env python3
"""End-to-end Arm B (Tibetan v4.2) full-document `.docx` deliverable runner.

Runs the full sequential v4.2 workflow on a showcase document from `data/processed/v42_doc_showcase/`
(`D1149.json` or `D1155.json`), producing:
  - Real bilingual Word `.docx` (`YYYY-MM-DD-HH.MMAM/PM-<short>-bo-en.docx`) with `Tibetan-MH22` &
    `Translation-Arial14` styles and genuine OOXML `word/footnotes.xml`
  - Running `<short>-ledger.md`
  - Resumable `<short>-work.md` + `<short>-work.jsonl`
  - 17-item §1.12 deterministic audit JSON (`verification-1.12.json`)
  - §1.13 run report + read-first priority list (`run-report.md`)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PIPELINE_SRC = REPO / "pipeline" / "src"
if str(PIPELINE_SRC) not in sys.path:
    sys.path.insert(0, str(PIPELINE_SRC))

from tibetan_workflow.export.docx_v42 import (  # noqa: E402
    build_v42_run_report,
    export_v42_docx,
    format_v42_filename,
    verify_v42_deliverable,
)
from tibetan_workflow.llm import backends as B  # noqa: E402
from tibetan_workflow.segment.tibetan_chunker import ChunkUnit, SourceFootnote  # noqa: E402
from tibetan_workflow.translate.v42_pipeline import (  # noqa: E402
    DEFAULT_V42_MODELS,
    TermLedger,
    V42RunConfig,
    WorkingFile,
    translate_chunk_v42,
)

SHOWCASE_DIR = REPO / "data" / "processed" / "v42_doc_showcase"
OUT_ROOT = HERE / "runs" / "v42_doc_showcase"


def run_doc_showcase(
    doc_path: Path,
    *,
    out_dir: Path | None = None,
    use_dharmamitra: bool = False,
    max_chunks: int | None = None,
    resume: bool = True,
    models: dict[str, str] | None = None,
    cache_dir: Path | str | None = B.DEFAULT_CACHE,
) -> dict[str, Any]:
    """Execute full-document Arm B v4.2 on a pre-chunked showcase JSON and export `.docx` + reports."""
    doc_data = json.loads(Path(doc_path).read_text(encoding="utf-8"))
    toh_id = str(doc_data.get("toh_id") or Path(doc_path).stem)
    short_name = f"{toh_id}-showcase"
    raw_chunks: list[dict[str, Any]] = list(doc_data.get("chunks") or [])
    if max_chunks is not None:
        raw_chunks = raw_chunks[:max_chunks]

    target_dir = Path(out_dir or (OUT_ROOT / toh_id))
    target_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = target_dir / f"{short_name}-ledger.md"
    work_path = target_dir / f"{short_name}-work.md"

    # Build ChunkUnit list for §1.10 resume integrity verification
    chunk_units: list[ChunkUnit] = []
    all_source_footnotes: list[dict[str, Any]] = []
    full_source_parts: list[str] = []
    for idx, ch in enumerate(raw_chunks, 1):
        raw_src = ch.get("src_annotated") or ch.get("src") or []
        tib_txt = "\n".join(str(s) for s in raw_src) if isinstance(raw_src, list) else str(raw_src)
        full_source_parts.append(tib_txt)
        sfns = [
            SourceFootnote(
                id=str(fn.get("id") or f"c{idx}_fn{k}"),
                text=str(fn.get("text") or ""),
                char_offset=int(fn.get("char_offset", -1)),
                syllable_idx=int(
                    fn["anchor_syllable_idx"]
                    if fn.get("anchor_syllable_idx") is not None
                    else fn.get("syllable_idx", -1)
                ),
                kind=str(fn.get("kind") or "variant"),
            )
            for k, fn in enumerate(ch.get("source_footnotes") or [], 1)
        ]
        for sfn in sfns:
            all_source_footnotes.append(sfn.to_dict())
        chunk_units.append(ChunkUnit(index=idx, text=tib_txt, syllables=0, source_footnotes=sfns))

    wf = WorkingFile(work_path)
    completed: dict[int, dict[str, Any]] = {}
    resumed_from: int | None = None
    if resume and wf.jsonl_path.exists():
        ok, _ = wf.verify_resume_integrity(chunk_units)
        if ok:
            completed = wf.load_completed()
            if completed:
                resumed_from = max(completed) + 1
        else:
            work_path = target_dir / f"{short_name}-work-fresh.md"
            wf = WorkingFile(work_path)

    ledger = (
        TermLedger.load_markdown(ledger_path)
        if (resume and ledger_path.exists() and completed)
        else TermLedger()
    )

    cfg = V42RunConfig(
        short_name=short_name,
        genre=str(doc_data.get("stratum") or doc_data.get("collection") or "a Classical Tibetan Buddhist treatise"),
        use_dharmamitra=use_dharmamitra,
        models={**DEFAULT_V42_MODELS, **(models or {})},
        cache_dir=cache_dir,
        work_dir=target_dir,
    )

    results: list[dict[str, Any]] = []
    for idx, ch in enumerate(raw_chunks, 1):
        if idx in completed:
            results.append(completed[idx])
            continue
        rec = translate_chunk_v42(ch, config=cfg, ledger=ledger, chunk_index=idx)
        wf.append_chunk(rec)
        ledger.save(ledger_path)
        results.append(rec)
        print(
            f"[v42-doc:{toh_id}] chunk {idx:02d}/{len(raw_chunks)} tier={rec['tier']:8s} "
            f"calls={rec['calls']} fns={rec['n_footnotes']} reviewer={rec['reviewer_ran']}",
            flush=True,
        )

    full_source_tibetan = "\n\n".join(full_source_parts)
    docx_name = format_v42_filename(short_name)
    docx_path = target_dir / docx_name
    exp_meta = export_v42_docx(results, docx_path)

    verification = verify_v42_deliverable(
        full_source_tibetan,
        results,
        docx_path=docx_path,
        ledger=ledger,
        source_footnotes=all_source_footnotes,
    )
    verif_path = target_dir / "verification-1.12.json"
    verif_path.write_text(json.dumps(verification, ensure_ascii=False, indent=2), encoding="utf-8")

    report_md = build_v42_run_report(results, verification, resumed_from=resumed_from)
    report_path = target_dir / "run-report.md"
    report_path.write_text(report_md, encoding="utf-8")

    return {
        "toh_id": toh_id,
        "n_chunks": len(results),
        "docx_path": str(docx_path),
        "ledger_path": str(ledger_path),
        "work_path": str(work_path),
        "verification_path": str(verif_path),
        "report_path": str(report_path),
        "export": exp_meta,
        "verification": verification,
        "resumed_from": resumed_from,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run full-document Arm B v4.2 .docx showcase")
    ap.add_argument("--doc", default="D1149", help="Showcase Toh ID (D1149, D1155) or path to JSON")
    ap.add_argument("--out-dir", type=Path, default=None)
    ap.add_argument("--with-dm", action="store_true", help="Enable DHARMAMITRA: yes 3rd witness")
    ap.add_argument("--max-chunks", type=int, default=None)
    ap.add_argument("--no-resume", action="store_true")
    args = ap.parse_args(argv)

    B.load_dotenv()
    p = Path(args.doc)
    doc_path = p if p.exists() else (SHOWCASE_DIR / f"{args.doc}.json")
    out = run_doc_showcase(
        doc_path,
        out_dir=args.out_dir,
        use_dharmamitra=args.with_dm,
        max_chunks=args.max_chunks,
        resume=not args.no_resume,
    )
    print(
        f"[v42-doc] DONE {out['toh_id']}: {out['docx_path']} "
        f"(§1.12 checks: {out['verification']['passed_count']}/{out['verification']['total']})",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
