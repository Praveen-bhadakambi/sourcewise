"""Sourcewise API - Day 3: login-protected uploads, document list, and /chat."""
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from app.config import settings
from app.db import get_conn, pgvector_installed
from app.deps import get_current_user, require_admin
from app.embedder import get_model
from app.generation import LLMError, answer_question
from app.ingestion import IngestionError, ingest_document
from app.parsers import ParseError
from app.permissions import VISIBLE_DOCUMENTS_SQL, visibility_params
from app.routes_auth import admin_router
from app.routes_auth import router as auth_router
from app.security import check_jwt_secret
from app.users import User


@asynccontextmanager
async def lifespan(app: FastAPI):
    check_jwt_secret()   # refuse to start without a proper JWT_SECRET
    get_model()          # load the embedding model now so the first request is not slow
    yield


app = FastAPI(title="Sourcewise", version="0.3.0", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(admin_router)


@app.get("/health")
def health():
    llm_configured = bool(settings.groq_api_key)
    try:
        return {"status": "ok", "database": True, "pgvector": pgvector_installed(),
                "llm_configured": llm_configured}
    except Exception as exc:
        return {"status": "degraded", "database": False, "llm_configured": llm_configured,
                "detail": str(exc)[:200]}


@app.post("/documents", status_code=201)
def upload_document(
    response: Response,
    file: UploadFile = File(...),
    department: str = Form("general"),
    access_level: str = Form("department"),
    title: str | None = Form(None),
    admin: User = Depends(require_admin),
):
    """Admins only. access_level: 'public' (everyone), 'department' (that department), 'admin' (admins only)."""
    try:
        result = ingest_document(
            filename=file.filename or "upload",
            data=file.file.read(),
            department=department,
            access_level=access_level,
            title=title or None,
            uploaded_by=admin.id,
        )
    except (IngestionError, ParseError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {exc}")

    if result["status"] == "skipped":
        response.status_code = 200
    return result


@app.get("/documents")
def list_documents(user: User = Depends(get_current_user)):
    """Lists only the documents the logged-in user is allowed to see."""
    with get_conn() as conn:
        rows = conn.execute(
            f"""SELECT d.id, d.title, d.filename, d.department, d.access_level, d.status,
                       d.error_message, d.created_at, COUNT(c.id) AS chunks
                FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
                WHERE {VISIBLE_DOCUMENTS_SQL}
                GROUP BY d.id ORDER BY d.created_at DESC""",
            visibility_params(user.role, user.department),
        ).fetchall()
    keys = ["id", "title", "filename", "department", "access_level", "status",
            "error_message", "created_at", "chunks"]
    return [dict(zip(keys, (str(v) if k in ("id", "created_at") else v for k, v in zip(keys, r)))) for r in rows]


@app.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: UUID, admin: User = Depends(require_admin)):
    with get_conn() as conn:
        deleted = conn.execute("DELETE FROM documents WHERE id = %s", (doc_id,)).rowcount
    if deleted == 0:
        raise HTTPException(status_code=404, detail="Document not found")
    return Response(status_code=204)


class ChatRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    debug: bool = False  # include retrieval scores in the response (useful for tuning)
    # Who is asking comes from the login token, not from this request body.


@app.post("/chat")
def chat(req: ChatRequest, user: User = Depends(get_current_user)):
    try:
        return answer_question(req.question.strip(), user.role, user.department, debug=req.debug)
    except LLMError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))
