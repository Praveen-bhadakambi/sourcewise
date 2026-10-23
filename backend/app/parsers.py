"""Turn an uploaded file (PDF, Markdown, TXT) into a list of text sections."""
import io
import re
from dataclasses import dataclass
from pathlib import Path


class ParseError(ValueError):
    """Raised when a file cannot be turned into text."""


@dataclass
class Section:
    text: str
    page: int | None = None      # PDFs: page number (1-based)
    section: str | None = None   # Markdown: nearest heading


def parse_document(filename: str, data: bytes) -> list[Section]:
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        sections = _parse_pdf(data)
    elif ext == ".md":
        sections = _parse_markdown(_decode(data))
    elif ext == ".txt":
        sections = [Section(text=_decode(data))]
    else:
        raise ParseError(f"Unsupported file type: {ext or 'no extension'}")

    sections = [s for s in sections if s.text.strip()]
    if not sections:
        raise ParseError(
            "No extractable text found. If this is a scanned PDF or a photo, "
            "it needs OCR, which this version does not support."
        )
    return sections


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _parse_pdf(data: bytes) -> list[Section]:
    from pypdf import PdfReader  # imported here so other file types work without it

    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise ParseError(f"Could not open PDF: {exc}") from exc

    if reader.is_encrypted:
        raise ParseError("Encrypted PDFs are not supported.")

    sections = []
    for number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        sections.append(Section(text=text, page=number))
    return sections


_HEADING = re.compile(r"^#{1,6}\s+(.*\S)\s*$")


def _parse_markdown(text: str) -> list[Section]:
    """Split Markdown at headings so each chunk knows which section it came from."""
    sections: list[Section] = []
    heading: str | None = None
    buffer: list[str] = []
    in_code_block = False

    def flush():
        if buffer:
            sections.append(Section(text="\n".join(buffer), section=heading))
            buffer.clear()

    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
        match = None if in_code_block else _HEADING.match(line)
        if match:
            flush()
            heading = match.group(1)
        else:
            buffer.append(line)
    flush()
    return sections
