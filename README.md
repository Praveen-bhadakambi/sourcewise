# Sourcewise

A permission-aware knowledge assistant that always shows its sources (RAG over PostgreSQL + pgvector).

**Status:** Day 2 of 5 - hybrid retrieval, cited answers, "not found" fallback.

## How it works

1. **Ingest:** upload PDF / Markdown / TXT -> parse -> chunk -> embed -> store in PostgreSQL (pgvector).
2. **Retrieve:** vector search + keyword search, merged with reciprocal rank fusion. Permission
   filtering happens inside the SQL query, before ranking.
3. **Answer:** the top passages go to an LLM (Groq) that must cite them as [1], [2]. Citations are
   mapped back to document, page and section. If the best passage is not similar enough, or the
   model finds no answer, or the answer cites nothing, the API replies "not found".

## Run locally

```bash
# 1. Database
docker compose up -d

# 2. Backend
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
# Windows:  copy .env.example .env      macOS/Linux:  cp .env.example .env
# then edit .env and set GROQ_API_KEY (never commit .env)
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs.

- `POST /documents` uploads a file. `GET /documents` lists files.
- `POST /chat` asks a question, e.g. `{"question": "How many days of annual leave do employees get?", "department": "hr"}`.

> **Note:** until Day 3, `role` and `department` in `/chat` are supplied by the caller. This is a
> demo of permission filtering, not real security. Day 3 replaces it with login tokens.

## Tests

```bash
cd backend && python -m pytest
```

## Roadmap

- [x] Day 1: schema, ingestion pipeline, deduplication
- [x] Day 2: hybrid retrieval, cited answers, "not found" fallback
- [ ] Day 3: auth and permission-aware search
- [ ] Day 4: UI, feedback, evaluation set
- [ ] Day 5: tuning, Docker, documentation
