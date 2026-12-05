"""Measures how well Sourcewise finds the right passage, and how well it says "not found".

Nothing here changes your real data. The corpus is loaded into a throwaway database called
`sourcewise_eval`, which is created at the start of a run and dropped at the end.

Gold labels name a DOCUMENT and an EVIDENCE PHRASE instead of a chunk number. A passage counts as
"right" if it comes from that document and contains the phrase, so the labels stay valid when you
change the chunk size.
"""
from __future__ import annotations

import json
import math
import re
import statistics
import subprocess
import time
import urllib.parse
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import psycopg

from app.config import settings
from app.ingestion import ingest_document
from app.parsers import parse_document
from app.retrieval import hybrid_search

EVAL_DB_NAME = "sourcewise_eval"
SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schema.sql"
SUPPORTED_SUFFIXES = {".pdf", ".md", ".txt"}
EVAL_ROLE, EVAL_DEPARTMENT = "employee", "general"   # the corpus is loaded as public documents
RANKS_KEPT = 10                                       # how many results to look at per question
HIT_LEVELS = (1, 3, 5, 10)
SWEEP_THRESHOLDS = [round(0.10 + 0.05 * i, 2) for i in range(11)]   # 0.10 ... 0.60
MIN_SAFE_GAP = 0.05    # real questions should score at least this far above the cutoff


class EvaluationError(Exception):
    """The question file or corpus is not usable. The message says what to fix."""


# ---------------------------------------------------------------- questions

@dataclass
class Question:
    id: str
    category: str
    question: str
    answerable: bool = True
    expected_doc: str | None = None
    evidence: list[str] = field(default_factory=list)
    answer_contains: list[str] = field(default_factory=list)
    absent_terms: list[str] = field(default_factory=list)


_ALLOWED_KEYS = {"id", "category", "question", "answerable", "expected_doc", "evidence",
                 "answer_contains", "absent_terms"}


def load_questions(path: str | Path) -> list[Question]:
    problems: list[str] = []
    questions: list[Question] = []
    seen: set[str] = set()
    for number, raw in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        where = f"line {number}"
        try:
            data = json.loads(line)
        except json.JSONDecodeError as exc:
            problems.append(f"{where}: not valid JSON ({exc.msg})")
            continue
        if not isinstance(data, dict):
            problems.append(f"{where}: each line must be a JSON object")
            continue

        unknown = set(data) - _ALLOWED_KEYS
        if unknown:
            problems.append(f"{where}: unknown field(s) {sorted(unknown)} (typo?)")
        for key in ("id", "category", "question"):
            if not isinstance(data.get(key), str) or not data[key].strip():
                problems.append(f"{where}: '{key}' is required")
        qid = str(data.get("id", f"line{number}"))
        if qid in seen:
            problems.append(f"{where}: duplicate id '{qid}'")
        seen.add(qid)

        answerable = data.get("answerable", True)
        if not isinstance(answerable, bool):
            problems.append(f"{where} ({qid}): 'answerable' must be true or false")
            answerable = True
        if answerable:
            if not isinstance(data.get("expected_doc"), str) or not data.get("expected_doc"):
                problems.append(f"{where} ({qid}): answerable questions need 'expected_doc'")
            evidence = data.get("evidence")
            if not isinstance(evidence, list) or not evidence or not all(isinstance(e, str) and e.strip() for e in evidence):
                problems.append(f"{where} ({qid}): answerable questions need 'evidence' (a list of phrases)")
        for key in ("evidence", "answer_contains", "absent_terms"):
            value = data.get(key, [])
            if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                problems.append(f"{where} ({qid}): '{key}' must be a list of strings")

        if not problems or all(not p.startswith(where) for p in problems):
            questions.append(Question(
                id=qid, category=str(data.get("category", "")), question=str(data.get("question", "")),
                answerable=answerable, expected_doc=data.get("expected_doc"),
                evidence=list(data.get("evidence", [])), answer_contains=list(data.get("answer_contains", [])),
                absent_terms=list(data.get("absent_terms", [])),
            ))
    if problems:
        raise EvaluationError("The question file has problems:\n  " + "\n  ".join(problems))
    if not questions:
        raise EvaluationError("The question file contains no questions.")
    return questions


def normalize(text: str) -> str:
    """Lowercase, collapse whitespace and straighten curly quotes, so matching ignores layout."""
    text = (text.replace("\u2019", "'").replace("\u2018", "'")
                .replace("\u201c", '"').replace("\u201d", '"'))
    return re.sub(r"\s+", " ", text).strip().lower()


# ---------------------------------------------------------------- corpus

def corpus_files(corpus_dir: str | Path) -> list[Path]:
    folder = Path(corpus_dir)
    if not folder.is_dir():
        raise EvaluationError(f"Corpus folder not found: {folder}")
    files = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_SUFFIXES)
    if not files:
        raise EvaluationError(f"No .pdf, .md or .txt files in {folder}")
    return files


def corpus_texts(corpus_dir: str | Path) -> dict[str, str]:
    """Document title (file name without extension) -> its full text, before any chunking."""
    texts = {}
    for path in corpus_files(corpus_dir):
        sections = parse_document(path.name, path.read_bytes())
        texts[path.stem] = "\n".join(s.text for s in sections)
    return texts


def lint(questions: list[Question], texts: dict[str, str]) -> tuple[list[str], list[str]]:
    """Check the gold labels against the documents. Needs no database and no model."""
    errors: list[str] = []
    warnings: list[str] = []
    normalized = {title: normalize(text) for title, text in texts.items()}
    whole_corpus = " ".join(normalized.values())

    for q in questions:
        if q.answerable:
            if q.expected_doc not in normalized:
                errors.append(f"{q.id}: expected_doc '{q.expected_doc}' is not a document in the corpus "
                              f"(documents: {', '.join(sorted(normalized))})")
                continue
            for phrase in q.evidence:
                needle = normalize(phrase)
                if needle not in normalized[q.expected_doc]:
                    errors.append(f"{q.id}: evidence phrase not found in {q.expected_doc}: \"{phrase}\"")
                others = [t for t, body in normalized.items() if t != q.expected_doc and needle in body]
                if others:
                    warnings.append(f"{q.id}: evidence phrase \"{phrase}\" also appears in {', '.join(others)}")
        else:
            for term in q.absent_terms:
                if normalize(term) in whole_corpus:
                    errors.append(f"{q.id}: marked unanswerable, but the corpus contains \"{term}\"")
    return errors, warnings


# ---------------------------------------------------------------- throwaway database

def _with_database(url: str, name: str) -> str:
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit(parts._replace(path="/" + name))


@dataclass
class EvalDatabase:
    documents: int
    chunks: list[dict]      # id, title, text, page, section


@contextmanager
def eval_database(corpus_dir: str | Path, chunk_words: int, overlap: int):
    """Create the throwaway database, load the corpus with the given chunking, and clean up after."""
    if overlap >= chunk_words:
        raise EvaluationError(f"overlap ({overlap}) must be smaller than the chunk size ({chunk_words})")
    files = corpus_files(corpus_dir)
    original = (settings.database_url, settings.chunk_words, settings.chunk_overlap_words)
    admin = psycopg.connect(_with_database(original[0], "postgres"), autocommit=True, connect_timeout=5)
    try:
        admin.execute(f"DROP DATABASE IF EXISTS {EVAL_DB_NAME} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {EVAL_DB_NAME}")
        url = _with_database(original[0], EVAL_DB_NAME)
        with psycopg.connect(url, autocommit=True) as conn:
            conn.execute(SCHEMA_PATH.read_text(encoding="utf-8"))

        settings.database_url = url
        settings.chunk_words = chunk_words
        settings.chunk_overlap_words = overlap
        for path in files:
            result = ingest_document(path.name, path.read_bytes(), department=EVAL_DEPARTMENT,
                                     access_level="public", title=path.stem)
            if result["status"] != "ready":
                raise EvaluationError(f"Could not index {path.name}: {result}. "
                                      "(Two files with identical content count as duplicates.)")
        with psycopg.connect(url) as conn:
            rows = conn.execute(
                """SELECT c.id, d.title, c.text, c.page, c.section
                   FROM chunks c JOIN documents d ON d.id = c.document_id ORDER BY c.id"""
            ).fetchall()
        yield EvalDatabase(
            documents=len(files),
            chunks=[{"id": r[0], "title": r[1], "text": r[2], "page": r[3], "section": r[4]} for r in rows],
        )
    finally:
        settings.database_url, settings.chunk_words, settings.chunk_overlap_words = original
        try:
            admin.execute(f"DROP DATABASE IF EXISTS {EVAL_DB_NAME} WITH (FORCE)")
        finally:
            admin.close()


# ---------------------------------------------------------------- retrieval measurements

@dataclass
class QuestionResult:
    id: str
    category: str
    question: str
    answerable: bool
    expected_doc: str | None
    gold_chunks: int                    # how many passages count as the right one
    first_gold_rank: int | None         # 1 = the right passage came first; None = not in the top results
    best_similarity: float              # what the "not found" gate looks at (best of the passages the app sends)
    top: list[dict]                     # the first few results, for the miss report


def gold_chunk_ids(q: Question, chunks: list[dict]) -> set[int]:
    needles = [normalize(p) for p in q.evidence]
    return {c["id"] for c in chunks
            if c["title"] == q.expected_doc and all(n in normalize(c["text"]) for n in needles)}


def evaluate_retrieval(questions: list[Question], chunks: list[dict]) -> list[QuestionResult]:
    results = []
    for q in questions:
        found = hybrid_search(q.question, EVAL_ROLE, EVAL_DEPARTMENT, top_k=RANKS_KEPT)
        sent_to_ai = found[: settings.top_k]
        best = max((c.similarity for c in sent_to_ai), default=0.0)
        gold = gold_chunk_ids(q, chunks) if q.answerable else set()
        rank = next((i for i, c in enumerate(found, start=1) if c.chunk_id in gold), None)
        results.append(QuestionResult(
            id=q.id, category=q.category, question=q.question, answerable=q.answerable,
            expected_doc=q.expected_doc, gold_chunks=len(gold), first_gold_rank=rank,
            best_similarity=round(best, 4),
            top=[{"title": c.doc_title, "page": c.page, "section": c.section,
                  "similarity": round(c.similarity, 3), "is_gold": c.chunk_id in gold,
                  "text": c.text[:90]} for c in found[:3]],
        ))
    return results


def _hit(results: list[QuestionResult], k: int) -> int:
    return sum(1 for r in results if r.first_gold_rank is not None and r.first_gold_rank <= k)


def _mrr(results: list[QuestionResult]) -> float:
    return sum(1 / r.first_gold_rank for r in results if r.first_gold_rank) / len(results) if results else 0.0


def retrieval_summary(results: list[QuestionResult]) -> dict:
    answerable = [r for r in results if r.answerable]

    def block(rs: list[QuestionResult]) -> dict:
        return {"questions": len(rs), **{f"hit@{k}": _hit(rs, k) for k in HIT_LEVELS}, "mrr": round(_mrr(rs), 4)}

    by_category: dict[str, dict] = {}
    by_document: dict[str, dict] = {}
    for r in answerable:
        by_category.setdefault(r.category, []).append(r)
        by_document.setdefault(r.expected_doc or "?", []).append(r)
    return {
        **block(answerable),
        "gold_missing": sum(1 for r in answerable if r.gold_chunks == 0),
        "by_category": {k: block(v) for k, v in sorted(by_category.items())},
        "by_document": {k: block(v) for k, v in sorted(by_document.items())},
    }


def chance_baseline(results: list[QuestionResult], passages: int) -> dict:
    """What a search that picked passages at random would score. Shows how hard the test really is."""
    answerable = [r for r in results if r.answerable]
    if not answerable or not passages:
        return {}
    return {f"hit@{k}": round(sum(min(1.0, k * r.gold_chunks / passages) for r in answerable) / len(answerable), 3)
            for k in HIT_LEVELS}


# ---------------------------------------------------------------- the "not found" gate

def _stats(values: list[float]) -> dict | None:
    if not values:
        return None
    return {"min": round(min(values), 3), "median": round(statistics.median(values), 3), "max": round(max(values), 3)}


def suggest_threshold(answerable_best: list[float], out_of_scope_best: list[float]) -> dict:
    """Pick a cutoff from the data. This is a suggestion from a small set, not a guarantee.

    A real gap between the two groups is rare, because unrelated questions that borrow words from the
    documents ("employees", "office") can score as high as real ones. So a gap smaller than MIN_SAFE_GAP is
    treated as no gap at all. In that case the suggestion protects real users first: it is the highest cutoff
    that keeps every answerable question at least MIN_SAFE_GAP above it. The unrelated questions that still
    pass then rely on the AI refusing them.
    """
    if not answerable_best or not out_of_scope_best:
        return {"value": None, "separated": False, "reason": "need both answerable and out-of-scope questions"}
    lowest_answerable, highest_out = min(answerable_best), max(out_of_scope_best)
    gap = lowest_answerable - highest_out
    if gap >= MIN_SAFE_GAP:
        return {"value": round((highest_out + lowest_answerable) / 2, 2), "separated": True, "gap": round(gap, 3),
                "reason": (f"every out-of-scope question scored below every answerable one, with a gap of {gap:.2f} "
                           f"({highest_out:.2f} to {lowest_answerable:.2f}); suggested the middle of the gap")}
    value = max(0.0, math.floor(round((lowest_answerable - MIN_SAFE_GAP) * 100, 6)) / 100)
    passing = sum(v >= value for v in out_of_scope_best)
    return {"value": value, "separated": False, "gap": round(gap, 3),
            "reason": (f"no safe gap: the lowest answerable question ({lowest_answerable:.3f}) and the highest "
                       f"out-of-scope one ({highest_out:.3f}) are only {gap:.3f} apart, which is noise. Suggested the "
                       f"highest cutoff that keeps every answerable question at least {MIN_SAFE_GAP} above it. "
                       f"{passing} of {len(out_of_scope_best)} out-of-scope questions still pass it, so the AI must "
                       f"refuse those (test with --with-llm)")}


def gate_summary(results: list[QuestionResult]) -> dict:
    answerable = [r.best_similarity for r in results if r.answerable]
    out_of_scope = [r.best_similarity for r in results if not r.answerable and r.category == "out_of_scope"]
    near_miss = [r.best_similarity for r in results if not r.answerable and r.category != "out_of_scope"]
    threshold = settings.min_similarity

    def at(t: float) -> dict:
        return {
            "threshold": t,
            "answerable_kept": sum(v >= t for v in answerable),
            "out_of_scope_rejected": sum(v < t for v in out_of_scope),
            "near_miss_rejected": sum(v < t for v in near_miss),
        }

    lowest_answerable = sorted((r for r in results if r.answerable), key=lambda r: r.best_similarity)[:5]
    highest_unanswerable = sorted((r for r in results if not r.answerable), key=lambda r: -r.best_similarity)[:6]
    thresholds = sorted(set(SWEEP_THRESHOLDS + [round(threshold, 2)]))
    return {
        "threshold": threshold,
        "counts": {"answerable": len(answerable), "out_of_scope": len(out_of_scope), "near_miss": len(near_miss)},
        "at_threshold": at(threshold),
        "similarity": {"answerable": _stats(answerable), "out_of_scope": _stats(out_of_scope), "near_miss": _stats(near_miss)},
        "sweep": [at(t) for t in thresholds],
        "suggestion": suggest_threshold(answerable, out_of_scope),
        "lowest_answerable": [{"id": r.id, "question": r.question, "similarity": r.best_similarity} for r in lowest_answerable],
        "highest_unanswerable": [{"id": r.id, "category": r.category, "question": r.question,
                                  "similarity": r.best_similarity} for r in highest_unanswerable],
    }


def failures(results: list[QuestionResult], limit: int = 12) -> list[dict]:
    """Answerable questions whose right passage was not in the top 5, worst first."""
    missed = [r for r in results if r.answerable and (r.first_gold_rank is None or r.first_gold_rank > 5)]
    missed.sort(key=lambda r: (r.first_gold_rank is not None, -(r.first_gold_rank or 0)))   # never found, then furthest down
    return [{"id": r.id, "category": r.category, "question": r.question, "expected_doc": r.expected_doc,
             "gold_chunks": r.gold_chunks, "first_gold_rank": r.first_gold_rank, "top": r.top} for r in missed[:limit]]


def slips(results: list[QuestionResult]) -> list[dict]:
    """Right passage found, but not first: these are the near-misses worth a look."""
    return [{"id": r.id, "question": r.question, "rank": r.first_gold_rank, "expected_doc": r.expected_doc,
             "ranked_first": r.top[0] if r.top else None}
            for r in results if r.answerable and r.first_gold_rank and 1 < r.first_gold_rank <= 5]


# ---------------------------------------------------------------- full pipeline (uses the AI)

def _contains_all(answer: str, requirements: list[str]) -> bool:
    text = normalize(answer)
    return all(any(normalize(alt) in text for alt in req.split("|")) for req in requirements)


def classify(q: Question, result: dict) -> str:
    if not q.answerable:
        return "answered_anyway" if result["answered"] else "correctly_refused"
    if not result["answered"]:
        return "wrongly_refused"
    if not _contains_all(result["answer"], q.answer_contains):
        return "wrong_answer"
    cited = {c["title"] for c in result["citations"]}
    return "correct" if q.expected_doc in cited else "wrong_source"


def evaluate_end_to_end(questions: list[Question], limit: int | None = None, delay: float = 1.0,
                        log=lambda message: None) -> dict:
    """Run each question through the whole app, including the AI. Needs GROQ_API_KEY; uses API calls."""
    from app.generation import LLMError, answer_with_trace

    chosen = questions[:limit] if limit else questions
    rows, counts = [], {}
    for index, q in enumerate(chosen, start=1):
        try:
            result, _ = answer_with_trace(q.question, EVAL_ROLE, EVAL_DEPARTMENT, debug=True)
        except LLMError as exc:
            rows.append({"id": q.id, "outcome": "error", "detail": str(exc)[:200]})
            counts["error"] = counts.get("error", 0) + 1
            log(f"  [{index}/{len(chosen)}] {q.id}: ERROR {str(exc)[:80]}")
            if exc.status_code == 503 or "401" in str(exc):     # a setup problem: stop instead of repeating it
                break
            time.sleep(delay)
            continue
        outcome = classify(q, result)
        counts[outcome] = counts.get(outcome, 0) + 1
        rows.append({"id": q.id, "category": q.category, "question": q.question, "outcome": outcome,
                     "answered": result["answered"], "reason": result.get("reason"),
                     "answer": result["answer"], "cited": [c["title"] for c in result["citations"]],
                     "raw_answer": result.get("debug", {}).get("raw_answer")})
        log(f"  [{index}/{len(chosen)}] {q.id}: {outcome}")
        if index < len(chosen):
            time.sleep(delay)

    refusal_reasons: dict[str, int] = {}
    for r in rows:
        if r["outcome"] == "wrongly_refused":
            refusal_reasons[r["reason"] or "unknown"] = refusal_reasons.get(r["reason"] or "unknown", 0) + 1

    cutoff_reasons = {"low_retrieval_confidence", "no_matching_content"}
    refused_by = {"cutoff": 0, "ai_said_not_found": 0, "uncited_answer_blocked": 0}
    blocked_answers = []
    for r in rows:
        if r["outcome"] != "correctly_refused":
            continue
        if r["reason"] in cutoff_reasons:
            refused_by["cutoff"] += 1                       # never reached the AI
        elif r["reason"] == "answer_had_no_valid_citations":
            refused_by["uncited_answer_blocked"] += 1       # the AI tried to answer; the citation rule stopped it
            blocked_answers.append({"id": r["id"], "question": r["question"], "raw_answer": r.get("raw_answer")})
        else:
            refused_by["ai_said_not_found"] += 1            # the AI itself said it could not find the answer

    answerable_rows = [r for r in rows if r["outcome"] in ("correct", "wrong_answer", "wrong_source", "wrongly_refused")]
    unanswerable_rows = [r for r in rows if r["outcome"] in ("correctly_refused", "answered_anyway")]
    return {
        "model": settings.groq_model, "asked": len(rows), "counts": counts,
        "answerable_total": len(answerable_rows), "unanswerable_total": len(unanswerable_rows),
        "refusal_reasons": refusal_reasons, "unanswerable_refused_by": refused_by, "blocked_answers": blocked_answers,
        "problems": [r for r in rows if r["outcome"] not in ("correct", "correctly_refused")],
    }


# ---------------------------------------------------------------- one full run

def _git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None
    except Exception:
        return None


def run_evaluation(corpus_dir, questions: list[Question], chunk_words: int, overlap: int,
                   with_llm: bool = False, limit: int | None = None, delay: float = 1.0,
                   log=lambda message: None, llm_questions: list[Question] | None = None) -> dict:
    with eval_database(corpus_dir, chunk_words, overlap) as database:
        log(f"  loaded {database.documents} documents as {len(database.chunks)} passages "
            f"(chunk size {chunk_words}, overlap {overlap})")
        results = evaluate_retrieval(questions, database.chunks)
        report = {
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "git_commit": _git_commit(),
            "settings": {
                "embedding_model": settings.embedding_model, "chunk_words": chunk_words,
                "chunk_overlap_words": overlap, "top_k": settings.top_k,
                "candidates_per_method": settings.candidates_per_method, "min_similarity": settings.min_similarity,
            },
            "corpus": {"documents": database.documents, "passages": len(database.chunks)},
            "questions": {"answerable": sum(q.answerable for q in questions),
                          "unanswerable": sum(not q.answerable for q in questions)},
            "retrieval": {**retrieval_summary(results), "chance": chance_baseline(results, len(database.chunks))},
            "gate": gate_summary(results),
            "failures": failures(results),
            "slips": slips(results),
        }
        if with_llm:
            log("  running the full pipeline with the AI (uses API calls)...")
            report["end_to_end"] = evaluate_end_to_end(llm_questions or questions, limit=limit, delay=delay, log=log)
    return report
