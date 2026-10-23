# Sourcewise

A permission-aware knowledge assistant that always shows its sources (RAG over PostgreSQL + pgvector).

**Status:** Day 1 of 5 - database, document ingestion (PDF / Markdown / TXT), chunking, embeddings.

## Run locally

```bash
# 1. Database
docker compose up -d

# 2. Backend
cd backend
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs, upload a file with `POST /documents`, then check `GET /documents`.

## Tests

```bash
cd backend && python -m pytest
```

## Roadmap

- [x] Day 1: schema, ingestion pipeline, deduplication
- [ ] Day 2: hybrid retrieval, cited answers, "not found" fallback
- [ ] Day 3: auth and permission-aware search
- [ ] Day 4: UI, feedback, evaluation set
- [ ] Day 5: tuning, Docker, documentation
