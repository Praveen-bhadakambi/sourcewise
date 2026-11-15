"""Permission-aware hybrid search: vector similarity + keyword search, merged with
reciprocal rank fusion (RRF).

Permission filtering happens INSIDE the query (in the `allowed` step), before any ranking,
so chunks a user may not see never reach the LLM.
"""
import re
from dataclasses import dataclass

from app.config import settings
from app.db import get_conn
from app.embedder import embed_texts, to_pgvector

RRF_K = 60  # standard RRF constant: score = 1/(60 + rank)

_WORD = re.compile(r"[a-z0-9]+")
_STOPWORDS = {
    "the", "and", "for", "are", "was", "were", "what", "when", "where", "which", "who", "whom",
    "how", "why", "does", "did", "can", "could", "should", "would", "will", "have", "has", "had",
    "with", "that", "this", "these", "those", "from", "into", "about", "any", "all", "get", "our",
    "your", "you", "not", "but", "per", "its", "their", "there", "than", "then", "them", "they",
    "his", "her", "she", "him", "also", "may", "many", "much", "some", "such", "been", "being",
    "give", "tell", "explain",
}


def build_or_tsquery(question: str) -> str:
    """Turn a natural-language question into an OR query for Postgres full-text search.

    Questions contain filler words ("how many ... do we get"), so requiring every word to match
    (the default) usually finds nothing. With OR, passages matching more words rank higher.
    Only letters and digits are kept, which also keeps the tsquery syntax safe.
    """
    words: list[str] = []
    for word in _WORD.findall(question.lower()):
        if len(word) >= 3 and word not in _STOPWORDS and word not in words:
            words.append(word)
    return " | ".join(words)


SEARCH_SQL = """
WITH allowed AS (
    SELECT c.id, c.document_id, c.text, c.page, c.section, c.embedding, c.tsv,
           d.title AS doc_title, d.filename
    FROM chunks c
    JOIN documents d ON d.id = c.document_id
    WHERE d.status = 'ready'
      AND (
            d.access_level = 'public'
         OR (d.access_level = 'department' AND d.department = %(dept)s)
         OR %(is_admin)s
      )
),
vec AS (
    SELECT id, ROW_NUMBER() OVER (ORDER BY embedding <=> %(qvec)s::vector) AS r
    FROM allowed
    ORDER BY embedding <=> %(qvec)s::vector
    LIMIT %(k)s
),
kw AS (
    SELECT id, ROW_NUMBER() OVER (
               ORDER BY ts_rank_cd(tsv, to_tsquery('english', %(qtext)s)) DESC) AS r
    FROM allowed
    WHERE tsv @@ to_tsquery('english', %(qtext)s)
    ORDER BY ts_rank_cd(tsv, to_tsquery('english', %(qtext)s)) DESC
    LIMIT %(k)s
)
SELECT a.id, a.document_id, a.doc_title, a.filename, a.text, a.page, a.section,
       1 - (a.embedding <=> %(qvec)s::vector)                          AS similarity,
       COALESCE(1.0 / (%(rrf)s + vec.r), 0) + COALESCE(1.0 / (%(rrf)s + kw.r), 0) AS fused_score,
       vec.r AS vector_rank,
       kw.r  AS keyword_rank
FROM allowed a
LEFT JOIN vec ON vec.id = a.id
LEFT JOIN kw  ON kw.id  = a.id
WHERE vec.id IS NOT NULL OR kw.id IS NOT NULL
ORDER BY fused_score DESC
LIMIT %(top_k)s
"""


@dataclass
class RetrievedChunk:
    chunk_id: int
    document_id: str
    doc_title: str
    filename: str
    text: str
    page: int | None
    section: str | None
    similarity: float          # cosine similarity to the question (about 0 to 1)
    fused_score: float         # RRF score, only meaningful for ordering
    vector_rank: int | None
    keyword_rank: int | None


def hybrid_search(
    question: str, role: str, department: str, top_k: int | None = None
) -> list[RetrievedChunk]:
    qvec = to_pgvector(embed_texts([question])[0])
    params = {
        "qvec": qvec,
        "qtext": build_or_tsquery(question),
        "dept": department,
        "is_admin": role == "admin",
        "k": settings.candidates_per_method,
        "rrf": RRF_K,
        "top_k": top_k or settings.top_k,
    }
    with get_conn() as conn:
        rows = conn.execute(SEARCH_SQL, params).fetchall()

    return [
        RetrievedChunk(
            chunk_id=r[0],
            document_id=str(r[1]),
            doc_title=r[2],
            filename=r[3],
            text=r[4],
            page=r[5],
            section=r[6],
            similarity=float(r[7]),
            fused_score=float(r[8]),
            vector_rank=int(r[9]) if r[9] is not None else None,
            keyword_rank=int(r[10]) if r[10] is not None else None,
        )
        for r in rows
    ]
