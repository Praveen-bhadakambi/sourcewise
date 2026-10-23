-- Internal Knowledge Base Assistant: PostgreSQL schema
-- Requires the pgvector extension (verify install steps in the current pgvector docs).
-- Embedding size below (384) matches all-MiniLM-L6-v2. If you use another
-- embedding model, change the number to that model's output dimension.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;  -- for gen_random_uuid()

-- ---------- Users and access control ----------

CREATE TABLE users (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email          TEXT NOT NULL UNIQUE,
    password_hash  TEXT NOT NULL,
    role           TEXT NOT NULL DEFAULT 'employee'
                   CHECK (role IN ('admin', 'employee')),
    department     TEXT NOT NULL DEFAULT 'general',
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------- Documents and chunks ----------

CREATE TABLE documents (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    title         TEXT NOT NULL,
    filename      TEXT NOT NULL,
    department    TEXT NOT NULL DEFAULT 'general',
    -- 'public' = everyone, 'department' = same department only, 'admin' = admins only
    access_level  TEXT NOT NULL DEFAULT 'department'
                  CHECK (access_level IN ('public', 'department', 'admin')),
    content_hash  TEXT NOT NULL,           -- SHA-256 of file; skip re-embedding if unchanged
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK (status IN ('pending', 'processing', 'ready', 'failed')),
    error_message TEXT,
    uploaded_by   UUID REFERENCES users(id) ON DELETE SET NULL,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_documents_department ON documents (department);
CREATE UNIQUE INDEX idx_documents_hash_per_dept ON documents (department, content_hash);

CREATE TABLE chunks (
    id            BIGSERIAL PRIMARY KEY,
    document_id   UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index   INT  NOT NULL,
    text          TEXT NOT NULL,
    page          INT,
    section       TEXT,
    embedding     vector(384) NOT NULL,
    -- generated column for keyword search
    tsv           tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    UNIQUE (document_id, chunk_index)
);

-- Vector index (HNSW needs pgvector 0.5.0 or newer; verify in current docs).
CREATE INDEX idx_chunks_embedding ON chunks
    USING hnsw (embedding vector_cosine_ops);

-- Keyword index
CREATE INDEX idx_chunks_tsv ON chunks USING GIN (tsv);

CREATE INDEX idx_chunks_document ON chunks (document_id);

-- ---------- Conversations ----------

CREATE TABLE conversations (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE messages (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    conversation_id  UUID NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role             TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    content          TEXT NOT NULL,
    answered         BOOLEAN,              -- false when the "not found" fallback fired
    latency_ms       INT,
    prompt_tokens    INT,
    completion_tokens INT,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_messages_conversation ON messages (conversation_id, created_at);
CREATE INDEX idx_messages_unanswered ON messages (created_at) WHERE answered = false;

-- ---------- Retrieval logs and feedback ----------

CREATE TABLE retrieval_logs (
    id          BIGSERIAL PRIMARY KEY,
    message_id  UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    chunk_id    BIGINT REFERENCES chunks(id) ON DELETE SET NULL,
    rank        INT NOT NULL,
    vector_score  REAL,
    keyword_score REAL,
    fused_score   REAL,
    cited       BOOLEAN NOT NULL DEFAULT false
);

CREATE INDEX idx_retrieval_logs_message ON retrieval_logs (message_id);

CREATE TABLE feedback (
    id          BIGSERIAL PRIMARY KEY,
    message_id  UUID NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
    user_id     UUID NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    rating      SMALLINT NOT NULL CHECK (rating IN (-1, 1)),
    comment     TEXT,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (message_id, user_id)
);

-- ---------- Reference query: permission-aware hybrid search ----------
-- Parameters: :qvec (query embedding), :qtext (query text),
--             :user_role, :user_dept, :k (candidates per method, e.g. 20)
--
-- Permission filtering happens INSIDE both searches, before ranking.
-- Results are merged with reciprocal rank fusion (k = 60 is a common default).
--
-- WITH allowed AS (
--     SELECT c.id, c.document_id, c.text, c.page, c.section, c.embedding, c.tsv
--     FROM chunks c
--     JOIN documents d ON d.id = c.document_id
--     WHERE d.status = 'ready'
--       AND (
--             d.access_level = 'public'
--          OR (d.access_level = 'department' AND d.department = :user_dept)
--          OR :user_role = 'admin'
--       )
-- ),
-- vec AS (
--     SELECT id, ROW_NUMBER() OVER (ORDER BY embedding <=> :qvec) AS r
--     FROM allowed
--     ORDER BY embedding <=> :qvec
--     LIMIT :k
-- ),
-- kw AS (
--     SELECT id, ROW_NUMBER() OVER (
--                ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('english', :qtext)) DESC) AS r
--     FROM allowed
--     WHERE tsv @@ websearch_to_tsquery('english', :qtext)
--     ORDER BY ts_rank_cd(tsv, websearch_to_tsquery('english', :qtext)) DESC
--     LIMIT :k
-- )
-- SELECT a.id, a.document_id, a.text, a.page, a.section,
--        COALESCE(1.0 / (60 + vec.r), 0) + COALESCE(1.0 / (60 + kw.r), 0) AS fused_score
-- FROM allowed a
-- LEFT JOIN vec ON vec.id = a.id
-- LEFT JOIN kw  ON kw.id  = a.id
-- WHERE vec.id IS NOT NULL OR kw.id IS NOT NULL
-- ORDER BY fused_score DESC
-- LIMIT 8;
