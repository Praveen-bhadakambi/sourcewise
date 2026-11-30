"""Command line for the evaluation.

    python -m evaluation.run                         measure retrieval and the "not found" cutoff
    python -m evaluation.run --lint                  check the question file only (no database, no model)
    python -m evaluation.run --show-chunks           print how the documents are split into passages
    python -m evaluation.run --chunk-words 120 180 250   compare chunk sizes
    python -m evaluation.run --with-llm --categories near_miss out_of_scope --delay 3
                                                     also run the full pipeline with the AI (uses API calls)
    python -m evaluation.run --corpus my_docs --questions my_questions.jsonl
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import psycopg

from app.chunker import chunk_sections
from app.config import settings
from app.parsers import parse_document
from evaluation import harness
from evaluation.report import render, render_sweep

HERE = Path(__file__).resolve().parent


def show_chunks(corpus: Path, chunk_words: int, overlap: int) -> int:
    for path in harness.corpus_files(corpus):
        chunks = chunk_sections(parse_document(path.name, path.read_bytes()), chunk_words, overlap)
        print(f"\n{path.name}: {len(chunks)} passages")
        for c in chunks:
            where = f"page {c.page}" if c.page is not None else (c.section or "")
            print(f"  [{c.index}] {where}: {c.text[:110]}{'...' if len(c.text) > 110 else ''}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evaluation.run", description="Evaluate Sourcewise search and answers.")
    parser.add_argument("--corpus", type=Path, default=HERE / "corpus", help="folder of .pdf/.md/.txt documents")
    parser.add_argument("--questions", type=Path, default=HERE / "questions.jsonl", help="the question file")
    parser.add_argument("--lint", action="store_true", help="only check the question file against the documents")
    parser.add_argument("--show-chunks", action="store_true", help="print the passages the documents are split into")
    parser.add_argument("--chunk-words", type=int, nargs="+", help="chunk size(s) in words; several values compare them")
    parser.add_argument("--overlap", type=int, help="overlap in words (default from settings)")
    parser.add_argument("--with-llm", action="store_true", help="also run the full pipeline with the AI")
    parser.add_argument("--categories", nargs="+", help="with --with-llm: only these question types, e.g. near_miss out_of_scope")
    parser.add_argument("--ids", nargs="+", help="with --with-llm: only these question ids, e.g. p05 c04 (good for debugging)")
    parser.add_argument("--limit", type=int, help="with --with-llm: only the first N questions")
    parser.add_argument("--delay", type=float, default=1.0, help="with --with-llm: seconds between AI calls")
    parser.add_argument("--name", default="latest", help="report file name inside evaluation/results/")
    parser.add_argument("--no-write", action="store_true", help="do not write report files")
    args = parser.parse_args(argv)

    try:
        questions = harness.load_questions(args.questions)
        texts = harness.corpus_texts(args.corpus)
        errors, warnings = harness.lint(questions, texts)
    except harness.EvaluationError as exc:
        print(f"Error: {exc}")
        return 2

    answerable = sum(q.answerable for q in questions)
    for warning in warnings:
        print(f"Warning: {warning}")
    if errors:
        print("The question labels do not match the documents:")
        for error in errors:
            print(f"  - {error}")
        print("Fix these first; measuring with wrong labels would give meaningless numbers.")
        return 2
    if args.lint:
        print(f"OK: {len(questions)} questions ({answerable} answerable, {len(questions) - answerable} unanswerable) "
              f"match the {len(texts)} documents.")
        return 0

    sizes = args.chunk_words or [settings.chunk_words]
    overlap = args.overlap if args.overlap is not None else settings.chunk_overlap_words
    if args.show_chunks:
        return show_chunks(args.corpus, sizes[0], overlap)

    llm_questions = None
    if args.ids:
        wanted = set(args.ids)
        missing = sorted(wanted - {q.id for q in questions})
        if missing:
            print(f"Error: no question has the id(s) {missing}.")
            return 2
        llm_questions = [q for q in questions if q.id in wanted]
    elif args.categories:
        llm_questions = [q for q in questions if q.category in set(args.categories)]
        if not llm_questions:
            known = sorted({q.category for q in questions})
            print(f"Error: no questions have type(s) {args.categories}. Types in this file: {', '.join(known)}")
            return 2

    results_dir = HERE / "results"
    reports = []
    try:
        for size in sizes:
            print(f"\nRunning evaluation (chunk size {size}) ...")
            reports.append(harness.run_evaluation(
                args.corpus, questions, size, overlap, with_llm=args.with_llm and len(sizes) == 1,
                limit=args.limit, delay=args.delay, log=print, llm_questions=llm_questions))
    except psycopg.OperationalError as exc:
        print(f"\nCould not reach PostgreSQL ({exc.__class__.__name__}). Start it with `docker compose up -d`.")
        return 3
    except harness.EvaluationError as exc:
        print(f"\nError: {exc}")
        return 2

    if len(reports) == 1:
        print("\n" + render(reports[0]))
        if not args.no_write:
            results_dir.mkdir(exist_ok=True)
            (results_dir / f"{args.name}.json").write_text(json.dumps(reports[0], indent=2), encoding="utf-8")
            (results_dir / f"{args.name}.md").write_text(render(reports[0], markdown=True), encoding="utf-8")
            print(f"Saved evaluation/results/{args.name}.md and .json")
    else:
        print("\n" + render_sweep(reports))
        if args.with_llm:
            print("(--with-llm is ignored when comparing several chunk sizes.)")
        if not args.no_write:
            results_dir.mkdir(exist_ok=True)
            (results_dir / "sweep.json").write_text(json.dumps(reports, indent=2), encoding="utf-8")
            (results_dir / "sweep.md").write_text(render_sweep(reports, markdown=True), encoding="utf-8")
            print("Saved evaluation/results/sweep.md and .json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
