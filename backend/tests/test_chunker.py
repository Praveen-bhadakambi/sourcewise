import pytest

from app.chunker import chunk_sections, split_words
from app.parsers import ParseError, Section, parse_document


def test_split_words_overlap():
    text = " ".join(str(i) for i in range(10))          # 0..9
    chunks = split_words(text, size=4, overlap=1)
    assert chunks == ["0 1 2 3", "3 4 5 6", "6 7 8 9"]


def test_split_words_short_text_is_one_chunk():
    assert split_words("just a few words", size=50, overlap=10) == ["just a few words"]


def test_overlap_must_be_smaller_than_size():
    with pytest.raises(ValueError):
        split_words("a b c", size=3, overlap=3)


def test_chunk_sections_keeps_page_and_numbers_chunks():
    sections = [
        Section(text="one two three four five six", page=1),
        Section(text="seven eight nine ten eleven twelve", page=2),
    ]
    chunks = chunk_sections(sections, size=6, overlap=0)
    assert [c.index for c in chunks] == [0, 1]
    assert [c.page for c in chunks] == [1, 2]


def test_tiny_fragments_are_dropped():
    assert chunk_sections([Section(text="too short")], size=10, overlap=0) == []


def test_nul_bytes_are_removed():
    assert "\x00" not in split_words("hello\x00 world foo bar baz", size=10, overlap=0)[0]


def test_markdown_headings_become_sections():
    md = "# Leave Policy\nEmployees get twenty days.\n\n## Carry Over\nFive days carry over.\n"
    sections = parse_document("handbook.md", md.encode())
    assert [s.section for s in sections] == ["Leave Policy", "Carry Over"]


def test_hash_inside_code_block_is_not_a_heading():
    md = "# Setup\n```\n# not a heading\n```\nDone.\n"
    sections = parse_document("a.md", md.encode())
    assert len(sections) == 1 and sections[0].section == "Setup"


def test_empty_text_file_is_rejected():
    with pytest.raises(ParseError):
        parse_document("empty.txt", b"   \n  ")


def test_unsupported_extension_is_rejected():
    with pytest.raises(ParseError):
        parse_document("notes.docx", b"data")
