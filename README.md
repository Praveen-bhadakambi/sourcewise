# Sourcewise

A permission-aware knowledge assistant that always shows its sources (RAG over PostgreSQL + pgvector).

**Status:** Day 3 of 5 - login, roles, and permission-aware search with tests.

## How it works

1. **Ingest (admins):** upload PDF / Markdown / TXT -> parse -> chunk -> embed -> store in PostgreSQL (pgvector).
   Each document has a department and an access level: `public`, `department` or `admin`.
2. **Log in:** users get a signed token (JWT). Their role and department are read from the database
   on every request, never from the token or the request body.
3. **Retrieve:** vector search + keyword search merged with reciprocal rank fusion. The permission rule
   runs inside the SQL query, before ranking, so forbidden passages never reach the LLM.
4. **Answer:** the top passages go to an LLM (Groq) that must cite them as [1], [2]. If the best passage
   is too weak, the model finds no answer, or the answer cites nothing, the API replies "not found".

## Who can see what

| Document access level | Who can read it |
|---|---|
| `public` | every logged-in user |
| `department` | users in that department, and admins |
| `admin` | admins only (even inside the owning department) |

Only admins can upload or delete documents and change users' roles or departments.
Self-registration always creates an `employee` in the `general` department.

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
```

Edit `backend/.env` (never commit it):

- `GROQ_API_KEY=` your Groq key
- `JWT_SECRET=` a random value of at least 32 characters:
  `python -c "import secrets; print(secrets.token_urlsafe(48))"`

```bash
# 3. Create the first admin (the password is typed at a hidden prompt)
python -m app.manage create-user --email admin@example.com --role admin --department hr

# 4. Start the API
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000/docs, click **Authorize**, and log in (the "username" is your email).

## Tests

```bash
cd backend && python -m pytest -v
```

The database tests create a throwaway `sourcewise_test` database and drop it afterwards, so your data
is never touched. They are skipped if PostgreSQL is not running.

`tests/test_permissions.py` proves that an employee can never retrieve admin-only passages or
another department's passages, no matter what they ask.

## Security notes and limitations

- Passwords are hashed with scrypt (Python standard library) and a random salt per user.
- Tokens expire (default 60 minutes). They cannot be revoked before they expire.
- No rate limiting or account lockout yet.
- No email verification or password reset.
- Run behind HTTPS in any real deployment.

## Roadmap

- [x] Day 1: schema, ingestion pipeline, deduplication
- [x] Day 2: hybrid retrieval, cited answers, "not found" fallback
- [x] Day 3: auth and permission-aware search
- [ ] Day 4: UI, feedback, evaluation set
- [ ] Day 5: tuning, Docker, documentation
