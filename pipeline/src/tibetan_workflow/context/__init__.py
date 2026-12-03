"""Context builders for Arms A, B (v4.2), and C (Chinese-Direct port)."""

from tibetan_workflow.context.chunk_context import (
    V42_GEMINI_MODEL,
    build_bidirectional_context,
    build_src10_context,
    build_v42_gemini_prompt,
    format_tibetan_work_metadata,
    infer_tibetan_school,
    next_sentences,
    prepare_v42_gemini_inputs,
    prev_chunks_for_v42,
    prev_sentences,
    strip_footnote_markers_for_gemini,
)

__all__ = [
    "V42_GEMINI_MODEL",
    "build_bidirectional_context",
    "build_src10_context",
    "build_v42_gemini_prompt",
    "format_tibetan_work_metadata",
    "infer_tibetan_school",
    "next_sentences",
    "prepare_v42_gemini_inputs",
    "prev_chunks_for_v42",
    "prev_sentences",
    "strip_footnote_markers_for_gemini",
]
