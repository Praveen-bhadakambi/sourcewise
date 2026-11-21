"""Upload -> parse -> chunk -> embed -> store. Skips files that were already uploaded."""
import hashlib
from pathlib import Path

import psycopg

from app.chunker import chunk_sections
from app.config import settings
from app.db import get_conn
from app.embedder import embed_texts, to_pgvector
from app.parsers import parse_document
from app.validation import ValidationFailed, normalize_department

ACCESS_LEVELS = ("public", "department", "admin")


class IngestionError(ValueError):
    """The file was rejected or could not be indexed (a client-side problem)."""


def ingest_document(
    filename: str,
    data: bytes,
    department: str = "general",
    access_level: str = "department",
    title: str | None = None,
    uploaded_by=None,
) -> dict:
    ext = Path(filename).suffix.lower()
    if ext not in settings.allowed_extensions:
        raise IngestionError(f"Unsupported file type '{ext}'. Allowed: {', '.join(settings.allowed_extensions)}")
    if access_level not in ACCESS_LEVELS:
        raise IngestionError(f"access_level must be one of {ACCESS_LEVELS}")
    try:
        department = normalize_department(department)   # 'HR ' and 'hr' are the same department
    except ValidationFailed as exc:
        raise IngestionError(str(exc))
    if not data:
        raise IngestionError("The uploaded file is empty.")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise IngestionError(f"File is larger than {settings.max_upload_mb} MB.")

    content_hash = hashlib.sha256(data).hexdigest()
    title = (title or Path(filename).stem).strip()

    # Step 1: register the document (or detect that it already exists).
    with get_conn() as conn:
        existing = conn.execute(
            "SELECT id, status FROM documents WHERE department = %s AND content_hash = %s",
            (department, content_hash),
        ).fetchone()
        if existing and existing[1] != "failed":
            return {"status": "skipped", "document_id": str(existing[0]),
                    "reason": "an identical file was already uploaded to this department"}
        if existing:  # previous attempt failed: clear it and retry
            conn.execute("DELETE FROM documents WHERE id = %s", (existing[0],))
        try:
            doc_id = conn.execute(
                """INSERT INTO documents (title, filename, department, access_level,
                                          content_hash, status, uploaded_by)
                   VALUES (%s, %s, %s, %s, %s, 'processing', %s) RETURNING id""",
                (title, filename, department, access_level, content_hash, uploaded_by),
            ).fetchone()[0]
            conn.commit()
        except psycopg.errors.UniqueViolation:  # two identical uploads at once
            conn.rollback()
            return {"status": "skipped", "reason": "an identical file is already being processed"}

    # Step 2: parse, chunk, embed, store.
    try:
        sections = parse_document(filename, data)
        chunks = chunk_sections(sections, settings.chunk_words, settings.chunk_overlap_words)
        if not chunks:
            raise IngestionError("The document has too little text to index.")
        vectors = embed_texts([c.text for c in chunks])
        rows = [
            (doc_id, c.index, c.text, c.page, c.section, to_pgvector(v))
            for c, v in zip(chunks, vectors)
        ]
        with get_conn() as conn:
            with conn.cursor() as cur:
                cur.executemany(
                    """INSERT INTO chunks (document_id, chunk_index, text, page, section, embedding)
                       VALUES (%s, %s, %s, %s, %s, %s::vector)""",
                    rows,
                )
            conn.execute(
                "UPDATE documents SET status = 'ready', updated_at = now() WHERE id = %s", (doc_id,)
            )
    except Exception as exc:
        _mark_failed(doc_id, str(exc))
        raise

    return {"status": "ready", "document_id": str(doc_id), "title": title,
            "department": department, "access_level": access_level, "chunks": len(chunks)}


def _mark_failed(doc_id, message: str) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE documents SET status = 'failed', error_message = %s, updated_at = now() WHERE id = %s",
            (message[:500], doc_id),
        )
