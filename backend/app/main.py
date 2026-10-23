"""Sourcewise API - Day 1: health check, document upload, list, delete."""
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import FastAPI, File, Form, HTTPException, Response, UploadFile

from app.db import get_conn, pgvector_installed
from app.embedder import get_model
from app.ingestion import IngestionError, ingest_document
from app.parsers import ParseError


@asynccontextmanager
async def lifespan(app: FastAPI):
    get_model()  # load the embedding model now so the first upload is not slow
    yield


app = FastAPI(title="Sourcewise", version="0.1.0", lifespan=lifespan)


@app.get("/health")
def health():
    try:
        return {"status": "ok", "database": True, "pgvector": pgvector_installed()}
    except Exception as exc:
        return {"status": "degraded", "database": False, "detail": str(exc)[:200]}


@app.post("/documents", status_code=201)
def upload_document(
    response: Response,
    file: UploadFile = File(...),
    department: str = Form("general"),
    access_level: str = Form("department"),
    title: str | None = Form(None),
):
    try:
        result = ingest_document(
            filename=file.filename or "upload",
            data=file.file.read(),
            department=department,
            access_level=access_level,
            title=title,
        )
    except (IngestionError, ParseError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}")

    if result["status"] == "skipped":
        response.status_code = 200
    return result


@app.get("/documents")
def list_documents():
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT d.id, d.title, d.filename, d.department, d.access_level, d.status,
                      d.error_message, d.created_at, COUNT(c.id) AS chunks
               FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
               GROUP BY d.id ORDER BY d.created_at DESC"""
        ).fetchall()
    keys = ["id", "title", "filename", "department", "access_level", "status",
            "error_message", "created_at", "chunks"]
    return [dict(zip(keys, (str(v) if k in ("id", "created_at") else v for k, v in zip(keys, r)))) for r in rows]


@app.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: UUID):
    with get_conn() as conn:
        deleted = conn.execute("DELETE FROM documents WHERE id = %s", (doc_id,)).rowcount
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Document not found")
    return Response(status_code=204)
