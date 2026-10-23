"""Split sections into overlapping, word-based chunks."""
from dataclasses import dataclass

from app.parsers import Section

MIN_CHUNK_WORDS = 5  # ignore fragments too small to be useful


@dataclass
class Chunk:
    index: int
    text: str
    page: int | None
    section: str | None


def split_words(text: str, size: int, overlap: int) -> list[str]:
    """Sliding window over words. Consecutive chunks share `overlap` words."""
    if size <= 0:
        raise ValueError("size must be positive")
    if not 0 <= overlap < size:
        raise ValueError("overlap must be >= 0 and smaller than size")

    text = text.replace("\x00", "")  # PostgreSQL text columns reject NUL bytes
    words = text.split()
    chunks: list[str] = []
    start = 0
    while start < len(words):
        end = min(start + size, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start = end - overlap
    return chunks


def chunk_sections(sections: list[Section], size: int, overlap: int) -> list[Chunk]:
    chunks: list[Chunk] = []
    for sec in sections:
        for piece in split_words(sec.text, size, overlap):
            if len(piece.split()) < MIN_CHUNK_WORDS:
                continue
            chunks.append(Chunk(index=len(chunks), text=piece, page=sec.page, section=sec.section))
    return chunks
