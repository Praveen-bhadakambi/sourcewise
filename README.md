# Sourcewise

A permission-aware knowledge assistant that always shows its sources (RAG over PostgreSQL + pgvector).

**Status:** Day 4 of 5 - web interface, chat logging, feedback and admin insights (evaluation set next).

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

Open http://127.0.0.1:8000/ for the web interface (or http://127.0.0.1:8000/docs for the raw API;
click **Authorize** there and log in, where the "username" is your email).

## The web interface

- **Ask:** type a question, get an answer with clickable [1], [2] markers that highlight the exact
  source passage (document, page or section). Rate each answer thumbs up or down, with an optional comment.
- **Documents:** see the documents you are allowed to read. Admins can upload and delete here.
- **Admin:** question counts, the questions that could not be answered (gaps in your documents),
  and the answers people rated "not helpful". Admins see the asker's department, not their email.

Text from documents and from the AI is always shown as plain text, never as HTML, and the page is
served with a Content-Security-Policy. A test fails if the script ever uses an HTML-injecting call.

## Evaluation

`backend/evaluation/` measures search and answer quality with numbers. It has a small fictional corpus
(8 documents, 55 labelled questions) and a command that reports Hit@1/3/5, MRR, how well the similarity cutoff
separates real questions from unrelated ones, and (optionally) the quality of full answers.

```bash
cd backend
python -m evaluation.run --lint     # check the labels against the documents
python -m evaluation.run            # measure retrieval and the cutoff
```

Results are written to `backend/evaluation/results/`. See `backend/evaluation/README.md` for how to read them and
how to evaluate your own documents.

## Screenshots

Add your own screenshots here (take them with your real documents):

```markdown
![Asking a question with cited sources](docs/screenshots/ask.png)
![Admin overview](docs/screenshots/admin.png)
```

## Logging

Every question, answer, the passages that were retrieved (with their scores and whether they were cited),
the response time, and any feedback are stored in PostgreSQL. This powers the admin views and is the
raw material for tuning retrieval. Questions can contain sensitive text, so treat the database accordingly.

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
- [x] Day 4: web interface, logging, feedback, admin insights
- [x] Day 4b: evaluation set and measuring tool
- [ ] Day 5: tuning, Docker, documentation
