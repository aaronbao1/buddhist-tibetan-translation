"""Tibetan segmentation and faithful v4.2 §1.2 chunker."""

from tibetan_workflow.segment.tibetan_chunker import (
    ChunkUnit,
    SourceFootnote,
    chunk_tibetan,
    count_tibetan_syllables,
    extract_inline_variants,
    is_already_shad_chunked,
    normalize_tibetan_for_integrity,
    split_tibetan_sentences,
    tibetan_syllables,
)

__all__ = [
    "ChunkUnit",
    "SourceFootnote",
    "chunk_tibetan",
    "count_tibetan_syllables",
    "extract_inline_variants",
    "is_already_shad_chunked",
    "normalize_tibetan_for_integrity",
    "split_tibetan_sentences",
    "tibetan_syllables",
]
