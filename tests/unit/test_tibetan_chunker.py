"""Offline unit tests for `tibetan_workflow.segment.tibetan_chunker` (v4.2 §1.2)."""

from __future__ import annotations

from tibetan_workflow.segment.tibetan_chunker import (
    SourceFootnote,
    chunk_tibetan,
    count_tibetan_syllables,
    extract_inline_variants,
    is_already_shad_chunked,
    normalize_tibetan_for_integrity,
)


def test_respects_existing_blank_line_shad_chunks() -> None:
    text = (
        "འདི་སྐད་བདག་གིས་ཐོས་པ་དུས་གཅིག་ན། བཅོམ་ལྡན་འདས་མཉན་ཡོད་ན་བཞུགས་སོ།\n\n"
        "དེ་ནས་ཚེ་དང་ལྡན་པ་ཤཱ་རིའི་བུས་འདི་སྐད་ཅེས་གསོལ་ཏོ།།"
    )
    assert is_already_shad_chunked(text) is True
    chunks = chunk_tibetan(text)
    assert len(chunks) == 2
    assert normalize_tibetan_for_integrity("".join(c.text for c in chunks)) == normalize_tibetan_for_integrity(text)


def test_mid_sentence_breaks_are_joined_and_rechunked_at_shads_only() -> None:
    # Mid-sentence folio breaks (no shad at line breaks)
    sentence = "བཅོམ་ལྡན་འདས་ཀྱིས་དགེ་སློང་རྣམས་ལ་བཀའ་སྩལ་པ་དེ་བཞིན་གཤེགས་པའི་ཆོས་ཐམས་ཅད་སྟོང་པ་ཉིད་ཡིན་ནོ། "
    raw = (
        "བཅོམ་ལྡན་འདས་ཀྱིས་\n\nདགེ་སློང་རྣམས་ལ་\nབཀའ་སྩལ་པ་"
        + "ཆོས་ཐམས་ཅད་སྟོང་པའོ། "
        + sentence * 14
    )
    assert is_already_shad_chunked(raw) is False
    chunks = chunk_tibetan(raw, target_syllables=150, max_syllables=210)
    assert len(chunks) >= 2
    # Every chunk ends at a shad
    for ch in chunks:
        assert ch.text.rstrip()[-1] in "།༎༔"
    # Zero syllable loss/addition/reordering
    assert normalize_tibetan_for_integrity("".join(c.text for c in chunks)) == normalize_tibetan_for_integrity(raw)


def test_never_splits_title_block_mantra_or_colophon() -> None:
    title = "༄༅། །རྒྱ་གར་སྐད་དུ། ཨཱརྱ་པྲཛྙཱ་པཱ་ར་མི་ཏཱ་ཧྲྀ་ད་ཡ། བོད་སྐད་དུ། འཕགས་པ་ཤེས་རབ་ཀྱི་ཕ་རོལ་ཏུ་ཕྱིན་པའི་སྙིང་པོ།"
    body = ("དེ་ནས་བྱང་ཆུབ་སེམས་དཔའ་སེམས་དཔའ་ཆེན་པོ་འཕགས་པ་སྤྱན་རས་གཟིགས་དབང་ཕྱུག་གིས་འདི་སྐད་ཅེས་སྨྲས་སོ། " * 9)
    mantra = "ཏདྱ་ཐཱ། ཨོཾ་ག་ཏེ་ག་ཏེ་པཱ་ར་ག་ཏེ། པཱ་ར་སཾ་ག་ཏེ་བོ་དྷི་སྭཱ་ཧཱ།"
    colophon = "འཕགས་པ་ཤེས་རབ་ཀྱི་ཕ་རོལ་ཏུ་ཕྱིན་པའི་སྙིང་པོ་རྫོགས་སོ།། རྒྱ་གར་གྱི་མཁན་པོ་བི་མ་ལ་མི་ཏྲ་དང་ལོ་ཙཱ་བ་རིན་ཆེན་སྡེས་བསྒྱུར་ཅིང་ཞུས་ཏེ་གཏན་ལ་ཕབ་པའོ།།"

    full = f"{title} {body} {mantra} {colophon}"
    chunks = chunk_tibetan(full, target_syllables=130, max_syllables=190)

    # Title block must remain intact inside a single chunk
    title_chunks = [c for c in chunks if "རྒྱ་གར་སྐད་དུ།" in c.text]
    assert len(title_chunks) == 1
    assert "བོད་སྐད་དུ།" in title_chunks[0].text
    assert "སྙིང་པོ།" in title_chunks[0].text

    # Mantra must remain intact inside a single chunk
    mantra_chunks = [c for c in chunks if "ཏདྱ་ཐཱ།" in c.text]
    assert len(mantra_chunks) == 1
    assert "སྭཱ་ཧཱ།" in mantra_chunks[0].text

    # Colophon must remain intact inside the final chunk
    assert "རྫོགས་སོ།།" in chunks[-1].text
    assert "གཏན་ལ་ཕབ་པའོ།།" in chunks[-1].text

    assert normalize_tibetan_for_integrity("".join(c.text for c in chunks)) == normalize_tibetan_for_integrity(full)


def test_preserves_inline_variants_and_source_footnotes() -> None:
    text = (
        "དེ་ནས་རྔོས་ ༼ དངོས ༽ པོ་ཐམས་ཅད་སྟོང་པར་བསྒོམ་[^fn1] པར་བྱའོ། "
        + "བྱང་ཆུབ་སེམས་དཔའ་རྣམས་ཀྱིས་ཤེས་རབ་བསྒོམ་པར་བྱའོ། " * 12
    )
    sfns = [SourceFootnote(id="fn1", text="P: སྒོམ། N: བསྒོམ།", kind="variant")]
    chunks = chunk_tibetan(text, source_footnotes=sfns, target_syllables=120)

    assert len(chunks) >= 2
    assert chunks[0].inline_variants == [{"body": "རྔོས", "inline": "དངོས"}]
    assert len(chunks[0].source_footnotes) == 1
    assert chunks[0].source_footnotes[0].id == "fn1"
    assert chunks[0].source_footnotes[0].syllable_idx > 0
    assert extract_inline_variants(" ".join(c.text for c in chunks)) == [{"body": "རྔོས", "inline": "དངོས"}]
    assert count_tibetan_syllables("བོད་སྐད་དུ།") == 3
