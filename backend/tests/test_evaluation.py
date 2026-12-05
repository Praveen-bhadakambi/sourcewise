"""Tests for the evaluation tools. These check the measuring code, not the quality of search."""
import json
import re
from pathlib import Path

import psycopg
import pytest

from app import generation
from app.config import settings
from evaluation import harness, run as run_module
from evaluation.harness import EvaluationError, Question, QuestionResult
from evaluation.report import render, render_sweep

EVAL_DIR = Path(__file__).resolve().parents[1] / "evaluation"
CORPUS = EVAL_DIR / "corpus"
QUESTIONS = EVAL_DIR / "questions.jsonl"


@pytest.fixture(autouse=True)
def pinned_settings(monkeypatch):
    """These tests must give the same result on every machine, so they do not use the cutoff or the number of
    passages from your .env. (Your real settings are only used when you run the evaluation itself.)"""
    monkeypatch.setattr(settings, "min_similarity", 0.30)
    monkeypatch.setattr(settings, "top_k", 5)
    monkeypatch.setattr(settings, "candidates_per_method", 20)


def result(qid="q", category="direct", answerable=True, rank=None, best=0.5, gold=1, doc="doc"):
    return QuestionResult(id=qid, category=category, question=f"question {qid}", answerable=answerable,
                          expected_doc=doc if answerable else None, gold_chunks=gold if answerable else 0,
                          first_gold_rank=rank, best_similarity=best, top=[])


# ---------- the bundled question set ----------

def test_bundled_questions_match_the_corpus_exactly():
    errors, warnings = harness.lint(harness.load_questions(QUESTIONS), harness.corpus_texts(CORPUS))
    assert errors == [] and warnings == []


def test_bundled_set_covers_every_question_type():
    questions = harness.load_questions(QUESTIONS)
    categories = {q.category for q in questions}
    assert {"direct", "paraphrase", "confusable", "mixed", "out_of_scope", "near_miss"} <= categories
    assert sum(q.answerable for q in questions) >= 30
    assert sum(not q.answerable for q in questions) >= 10


HOLDOUT = EVAL_DIR / "questions_holdout.jsonl"


def test_holdout_questions_match_the_corpus_exactly():
    errors, warnings = harness.lint(harness.load_questions(HOLDOUT), harness.corpus_texts(CORPUS))
    assert errors == [] and warnings == []


def test_holdout_asks_about_facts_the_first_set_never_asked():
    first, holdout = harness.load_questions(QUESTIONS), harness.load_questions(HOLDOUT)
    seen_evidence = {harness.normalize(e) for q in first for e in q.evidence}
    reused = [q.id for q in holdout if any(harness.normalize(e) in seen_evidence for e in q.evidence)]
    assert reused == [], f"held-out questions reuse facts from the first set: {reused}"
    assert not {q.id for q in first} & {q.id for q in holdout}
    assert not {harness.normalize(q.question) for q in first} & {harness.normalize(q.question) for q in holdout}


def test_holdout_has_every_question_type_and_unanswerable_ones():
    holdout = harness.load_questions(HOLDOUT)
    assert {"direct", "paraphrase", "confusable", "mixed", "out_of_scope", "near_miss"} <= {q.category for q in holdout}
    assert sum(q.answerable for q in holdout) >= 20 and sum(not q.answerable for q in holdout) >= 8


def test_lint_command_succeeds_on_the_bundled_set(capsys):
    assert run_module.main(["--lint"]) == 0
    assert "OK" in capsys.readouterr().out


# ---------- question file checks ----------

def write(tmp_path, *lines):
    path = tmp_path / "q.jsonl"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def test_loader_ignores_comments_and_blank_lines(tmp_path):
    path = write(tmp_path, "# a comment", "", json.dumps(
        {"id": "a", "category": "x", "question": "Q?", "expected_doc": "d", "evidence": ["e"]}))
    assert [q.id for q in harness.load_questions(path)] == ["a"]


@pytest.mark.parametrize("line, fragment", [
    ("not json", "not valid JSON"),
    ('{"id": "a", "category": "x", "question": "Q?"}', "need 'expected_doc'"),
    ('{"id": "a", "category": "x", "question": "Q?", "expected_doc": "d"}', "need 'evidence'"),
    ('{"id": "a", "category": "x", "question": "Q?", "expected_doc": "d", "evidence": ["e"], "evidnce": []}', "unknown field"),
    ('{"category": "x", "question": "Q?", "answerable": false}', "'id' is required"),
    ('{"id": "a", "category": "x", "question": "Q?", "answerable": "no"}', "must be true or false"),
])
def test_loader_reports_problems_clearly(tmp_path, line, fragment):
    with pytest.raises(EvaluationError, match=re.escape(fragment)):
        harness.load_questions(write(tmp_path, line))


def test_loader_rejects_duplicate_ids(tmp_path):
    line = json.dumps({"id": "a", "category": "x", "question": "Q?", "answerable": False})
    with pytest.raises(EvaluationError, match="duplicate id"):
        harness.load_questions(write(tmp_path, line, line))


def test_lint_catches_wrong_labels():
    texts = {"handbook": "Employees get 22 days of leave. Visitors sign in.", "other": "Visitors sign in at reception."}
    questions = [
        Question("a", "x", "Q", expected_doc="missing_doc", evidence=["22 days"]),
        Question("b", "x", "Q", expected_doc="handbook", evidence=["25 days of leave"]),
        Question("c", "x", "Q", expected_doc="handbook", evidence=["visitors sign in"]),
        Question("d", "x", "Q", answerable=False, absent_terms=["leave"]),
        Question("e", "x", "Q", expected_doc="handbook", evidence=["22   DAYS of leave"]),   # layout and case do not matter
    ]
    errors, warnings = harness.lint(questions, texts)
    assert any(e.startswith("a:") and "not a document" in e for e in errors)
    assert any(e.startswith("b:") and "not found" in e for e in errors)
    assert any(e.startswith("d:") and "contains" in e for e in errors)
    assert not any(e.startswith("e:") for e in errors)
    assert any(w.startswith("c:") and "also appears in other" in w for w in warnings)


def test_bad_labels_stop_the_run_before_measuring(tmp_path, capsys):
    bad = write(tmp_path, json.dumps({"id": "a", "category": "x", "question": "Q?",
                                      "expected_doc": "brightwave_handbook", "evidence": ["a phrase that is not there"]}))
    assert run_module.main(["--questions", str(bad), "--lint"]) == 2
    assert "do not match the documents" in capsys.readouterr().out


def test_normalize_ignores_case_spacing_and_curly_quotes():
    assert harness.normalize("  Days’  NOTICE\n here ") == "days' notice here"


# ---------- the measurements ----------

def test_retrieval_metrics_are_computed_correctly():
    results = [result("1", rank=1), result("2", rank=2), result("3", rank=4), result("4", rank=None),
               result("u", answerable=False)]
    summary = harness.retrieval_summary(results)
    assert summary["questions"] == 4                      # unanswerable questions are not part of retrieval
    assert (summary["hit@1"], summary["hit@3"], summary["hit@5"], summary["hit@10"]) == (1, 2, 3, 3)
    assert summary["mrr"] == round((1 + 1 / 2 + 1 / 4 + 0) / 4, 4)


def test_breakdowns_group_by_type_and_document():
    results = [result("1", "direct", rank=1, doc="a"), result("2", "paraphrase", rank=None, doc="a"),
               result("3", "direct", rank=3, doc="b")]
    summary = harness.retrieval_summary(results)
    assert summary["by_category"]["direct"]["hit@1"] == 1 and summary["by_category"]["direct"]["hit@3"] == 2
    assert summary["by_category"]["paraphrase"]["hit@10"] == 0
    assert summary["by_document"]["a"]["questions"] == 2


def test_questions_with_no_matching_passage_are_flagged():
    assert harness.retrieval_summary([result("1", rank=None, gold=0), result("2", rank=1)])["gold_missing"] == 1


def test_random_guessing_baseline():
    # 1 right passage among 20: guessing 5 passages hits 25% of the time
    baseline = harness.chance_baseline([result("1", gold=1)], passages=20)
    assert baseline["hit@5"] == 0.25 and baseline["hit@1"] == 0.05 and baseline["hit@10"] == 0.5


def test_gate_counts_at_the_configured_cutoff(monkeypatch):
    monkeypatch.setattr(settings, "min_similarity", 0.30)
    results = [result("a1", best=0.8), result("a2", best=0.29),
               result("o1", "out_of_scope", answerable=False, best=0.1),
               result("o2", "out_of_scope", answerable=False, best=0.31),
               result("n1", "near_miss", answerable=False, best=0.6)]
    gate = harness.gate_summary(results)
    assert gate["at_threshold"] == {"threshold": 0.3, "answerable_kept": 1, "out_of_scope_rejected": 1, "near_miss_rejected": 0}
    assert gate["counts"] == {"answerable": 2, "out_of_scope": 2, "near_miss": 1}
    assert any(x["threshold"] == 0.3 for x in gate["sweep"])


def test_threshold_suggestion_uses_the_gap_when_groups_separate():
    suggestion = harness.suggest_threshold([0.6, 0.5, 0.4], [0.1, 0.2])
    assert suggestion["separated"] is True and suggestion["value"] == 0.3


def test_a_tiny_gap_is_not_treated_as_separation():
    # the real situation from the first full run: 0.304 (unrelated) against 0.308 (real) is noise
    suggestion = harness.suggest_threshold([0.308, 0.35, 0.52, 0.84], [0.04, 0.17, 0.304])
    assert suggestion["separated"] is False
    assert suggestion["value"] == 0.25                      # keeps the lowest real question 0.058 above the cutoff
    assert "no safe gap" in suggestion["reason"] and "1 of 3" in suggestion["reason"]


def test_threshold_suggestion_when_groups_overlap():
    suggestion = harness.suggest_threshold([0.6, 0.5, 0.2], [0.1, 0.25])
    assert suggestion["separated"] is False and suggestion["value"] is not None


def test_threshold_suggestion_needs_both_groups():
    assert harness.suggest_threshold([], [0.1])["value"] is None


def test_misses_are_listed_worst_first_and_slips_separately():
    results = [result("late", rank=6), result("miss", rank=None), result("later", rank=9),
               result("slip", rank=3), result("ok", rank=1)]
    assert [f["id"] for f in harness.failures(results)] == ["miss", "later", "late"]   # never found first
    assert [s["id"] for s in harness.slips(results)] == ["slip"]


# ---------- grading full answers ----------

def answer(answered=True, text="", cited=()):
    return {"answered": answered, "answer": text, "citations": [{"title": t} for t in cited]}


def test_answer_grading_covers_every_outcome():
    q = Question("a", "x", "Q", expected_doc="doc", evidence=["e"], answer_contains=["22", "days|day"])
    assert harness.classify(q, answer(True, "You get 22 days [1].", ["doc"])) == "correct"
    assert harness.classify(q, answer(True, "You get 25 days.", ["doc"])) == "wrong_answer"
    assert harness.classify(q, answer(True, "You get 22 days.", ["other"])) == "wrong_source"
    assert harness.classify(q, answer(False)) == "wrongly_refused"
    u = Question("u", "out_of_scope", "Q", answerable=False)
    assert harness.classify(u, answer(False)) == "correctly_refused"
    assert harness.classify(u, answer(True, "made up")) == "answered_anyway"


# ---------- reports ----------

def sample_report():
    results = [result("1", rank=1), result("2", "paraphrase", rank=None),
               result("u", "out_of_scope", answerable=False, best=0.05)]
    return {
        "generated_at": "2026-01-01 00:00 UTC", "git_commit": "abc1234",
        "settings": {"embedding_model": "m", "chunk_words": 180, "chunk_overlap_words": 30, "top_k": 5,
                     "candidates_per_method": 20, "min_similarity": 0.3},
        "corpus": {"documents": 2, "passages": 10}, "questions": {"answerable": 2, "unanswerable": 1},
        "retrieval": {**harness.retrieval_summary(results), "chance": harness.chance_baseline(results, 10)},
        "gate": harness.gate_summary(results), "failures": harness.failures(results), "slips": harness.slips(results),
    }


@pytest.mark.parametrize("markdown", [False, True])
def test_reports_render_in_both_formats(markdown):
    text = render(sample_report(), markdown=markdown)
    for expected in ("Hit@1", "MRR", "Random guessing", "MIN_SIMILARITY = 0.3", "Suggested cutoff", "abc1234"):
        assert expected in text
    assert ("| Metric |" in text) == markdown


def test_sweep_report_lists_every_chunk_size_with_the_cutoff_gap():
    a, b = sample_report(), sample_report()
    b["settings"]["chunk_words"] = 90
    text = render_sweep([a, b])
    assert "180/30" in text and "90/30" in text
    assert "Gap" in text and "Lowest real" in text and "Highest unrelated" in text


def test_report_explains_what_similarity_cannot_do():
    assert "Similarity cannot tell a near-miss question from a real one" in render(sample_report())


# ---------- a real run, against the database, with stand-in embeddings ----------

def eval_db_exists():
    with psycopg.connect(harness._with_database(settings.database_url, "postgres"), autocommit=True) as conn:
        return conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (harness.EVAL_DB_NAME,)).fetchone() is not None


def test_full_run_produces_a_consistent_report_and_cleans_up(test_database):
    questions = harness.load_questions(QUESTIONS)
    report = harness.run_evaluation(CORPUS, questions, chunk_words=180, overlap=30)

    assert report["corpus"]["documents"] == 8 and report["corpus"]["passages"] > 20
    unanswerable = sum(not q.answerable for q in questions)
    out_of_scope = sum(q.category == "out_of_scope" for q in questions)
    assert report["questions"] == {"answerable": 34, "unanswerable": unanswerable}
    r = report["retrieval"]
    assert r["questions"] == 34 and r["gold_missing"] == 0
    assert 0 <= r["hit@1"] <= r["hit@3"] <= r["hit@5"] <= r["hit@10"] <= 34
    assert r["hit@1"] / 34 <= r["mrr"] <= 1
    assert sum(b["questions"] for b in r["by_category"].values()) == 34
    assert sum(b["questions"] for b in r["by_document"].values()) == 34
    assert report["gate"]["counts"] == {"answerable": 34, "out_of_scope": out_of_scope, "near_miss": unanswerable - out_of_scope}
    assert not eval_db_exists(), "the throwaway database must be removed afterwards"
    assert "sourcewise_eval" not in settings.database_url          # settings are restored


def test_smaller_chunks_make_more_passages(test_database):
    questions = harness.load_questions(QUESTIONS)[:3]
    small = harness.run_evaluation(CORPUS, questions, chunk_words=40, overlap=10)
    large = harness.run_evaluation(CORPUS, questions, chunk_words=180, overlap=30)
    assert small["corpus"]["passages"] > large["corpus"]["passages"]


def test_overlap_larger_than_chunk_is_rejected(test_database):
    with pytest.raises(EvaluationError, match="overlap"):
        with harness.eval_database(CORPUS, chunk_words=30, overlap=30):
            pass


def test_throwaway_database_is_removed_even_if_something_fails(test_database):
    with pytest.raises(RuntimeError):
        with harness.eval_database(CORPUS, 180, 30):
            raise RuntimeError("simulated failure")
    assert not eval_db_exists()


def test_full_pipeline_grading_agrees_with_the_retrieval_measurement(test_database, monkeypatch):
    """Two independent code paths must agree: the pipeline's 'correct' count must equal the number of questions
    whose right passage was in the top 5 and above the cutoff."""
    questions = harness.load_questions(QUESTIONS)
    by_text = {q.question: q for q in questions}

    def perfect_ai(messages):
        content = messages[1]["content"]
        asked = by_text[content.split("Question:")[-1].strip()]
        if not asked.answerable:
            return "NOT_FOUND"
        passages = re.findall(r"\[(\d+)\] \([^)]*\)\n(.*?)(?=\n\n\[\d+\] \(|\n\nQuestion:)", content, re.S)
        for ref, text in passages:
            if all(harness.normalize(p) in harness.normalize(text) for p in asked.evidence):
                return " ".join(req.split("|")[0] for req in asked.answer_contains) + f" [{ref}]"
        return "NOT_FOUND"

    monkeypatch.setattr(generation, "call_llm", perfect_ai)
    with harness.eval_database(CORPUS, 180, 30) as database:
        retrieval = harness.evaluate_retrieval(questions, database.chunks)
        e2e = harness.evaluate_end_to_end(questions, delay=0)

    reachable = sum(1 for r in retrieval if r.answerable and r.first_gold_rank is not None
                    and r.first_gold_rank <= settings.top_k and r.best_similarity >= settings.min_similarity)
    assert e2e["counts"].get("correct", 0) == reachable
    assert e2e["counts"].get("correct", 0) + e2e["counts"].get("wrongly_refused", 0) == 34
    assert sum(e2e["refusal_reasons"].values()) == e2e["counts"].get("wrongly_refused", 0)   # every refusal is explained
    assert e2e["counts"].get("correctly_refused", 0) == sum(not q.answerable for q in questions)
    assert "answered_anyway" not in e2e["counts"]


def test_pipeline_grading_flags_made_up_answers(test_database, monkeypatch):
    monkeypatch.setattr(generation, "call_llm", lambda messages: "Yes, definitely [1].")
    questions = [q for q in harness.load_questions(QUESTIONS) if not q.answerable]
    with harness.eval_database(CORPUS, 180, 30):
        e2e = harness.evaluate_end_to_end(questions, delay=0)
    assert sum(e2e["counts"].values()) == len(questions)
    assert set(e2e["counts"]) <= {"answered_anyway", "correctly_refused"}
    assert len(e2e["problems"]) == e2e["counts"].get("answered_anyway", 0)


def test_pipeline_stops_on_a_setup_problem(test_database, monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "")
    questions = harness.load_questions(QUESTIONS)
    with harness.eval_database(CORPUS, 180, 30):
        e2e = harness.evaluate_end_to_end([q for q in questions if q.answerable], delay=0)
    assert e2e["counts"] == {"error": 1} and e2e["asked"] == 1       # stops at the first error instead of repeating it


# ---------- diagnostics added after the first real run ----------

def test_report_names_the_questions_closest_to_the_cutoff(monkeypatch):
    monkeypatch.setattr(settings, "min_similarity", 0.30)
    results = [result(f"a{i}", best=0.30 + i / 100) for i in range(8)] + [
        result("o1", "out_of_scope", answerable=False, best=0.12),
        result("o2", "out_of_scope", answerable=False, best=0.27),
        result("n1", "near_miss", answerable=False, best=0.55)]
    gate = harness.gate_summary(results)
    assert [x["id"] for x in gate["lowest_answerable"]] == ["a0", "a1", "a2", "a3", "a4"]     # lowest first, five of them
    assert [x["id"] for x in gate["highest_unanswerable"]][:3] == ["n1", "o2", "o1"]          # highest first


def test_a_slip_says_what_ranked_first_instead():
    first = {"title": "wrong_doc", "page": None, "section": "Sick Leave", "similarity": 0.61, "is_gold": False, "text": "Employees..."}
    slipped = result("slip", rank=2)
    slipped.top = [first]
    found = harness.slips([slipped, result("fine", rank=1)])
    assert [x["id"] for x in found] == ["slip"] and found[0]["ranked_first"]["title"] == "wrong_doc"


def test_report_shows_cutoff_margins_and_slip_details():
    report = sample_report()
    report["slips"] = [{"id": "s1", "question": "Q?", "rank": 2, "expected_doc": "doc",
                        "ranked_first": {"title": "wrong_doc", "page": None, "section": "Sick Leave", "similarity": 0.6, "text": "abc"}}]
    text = render(report)
    assert "closest to the cutoff" in text and "Margin over cutoff" in text and "Margin under cutoff" in text
    assert "ranked first instead: wrong_doc Sick Leave" in text


def test_the_ai_run_can_be_limited_to_some_question_types(test_database, monkeypatch):
    monkeypatch.setattr(generation, "call_llm", lambda messages: "NOT_FOUND")
    questions = harness.load_questions(QUESTIONS)
    chosen = [q for q in questions if q.category in ("near_miss", "out_of_scope")]
    report = harness.run_evaluation(CORPUS, questions, 180, 30, with_llm=True, delay=0, llm_questions=chosen)
    assert report["end_to_end"]["asked"] == len(chosen)
    assert report["end_to_end"]["counts"] == {"correctly_refused": len(chosen)}


def test_unknown_question_type_is_reported(capsys):
    assert run_module.main(["--with-llm", "--categories", "no_such_type"]) == 2
    assert "no_such_type" in capsys.readouterr().out


# ---------- diagnostics added after the first AI runs ----------

def test_a_refusal_for_missing_citations_keeps_the_raw_text(test_database, monkeypatch):
    monkeypatch.setattr(generation, "call_llm", lambda messages: "Yes, you may work abroad.")      # no [n] marker
    questions = [q for q in harness.load_questions(QUESTIONS) if q.id == "p05"]
    with harness.eval_database(CORPUS, 180, 30):
        e2e = harness.evaluate_end_to_end(questions, delay=0)
    assert e2e["counts"] == {"wrongly_refused": 1}
    assert e2e["problems"][0]["reason"] == "answer_had_no_valid_citations"
    assert e2e["problems"][0]["raw_answer"] == "Yes, you may work abroad."
    assert "what the AI actually wrote" in render({**sample_report(), "end_to_end": {**e2e, "model": "m"}})


def test_refusals_are_split_into_cutoff_and_ai(test_database, monkeypatch):
    monkeypatch.setattr(generation, "call_llm", lambda messages: "NOT_FOUND")
    questions = [q for q in harness.load_questions(QUESTIONS) if not q.answerable]
    with harness.eval_database(CORPUS, 180, 30):
        e2e = harness.evaluate_end_to_end(questions, delay=0)
    by = e2e["unanswerable_refused_by"]
    assert by["cutoff"] + by["ai_said_not_found"] == len(questions) == e2e["counts"]["correctly_refused"]
    assert by["uncited_answer_blocked"] == 0
    assert by["cutoff"] > 0                                  # the cutoff stops most unrelated questions


def test_questions_can_be_chosen_by_id(capsys):
    assert run_module.main(["--with-llm", "--ids", "zz99"]) == 2
    assert "zz99" in capsys.readouterr().out


class FakeResponse:
    status_code = 200

    def __init__(self, content, finish_reason):
        self._body = {"choices": [{"message": {"content": content}, "finish_reason": finish_reason}]}

    def json(self):
        return self._body


def test_an_empty_ai_answer_does_not_crash_and_warns_when_cut_off(monkeypatch, caplog):
    import requests
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(requests, "post", lambda *a, **k: FakeResponse(None, "length"))
    with caplog.at_level("WARNING", logger="sourcewise"):
        assert generation.call_llm([{"role": "user", "content": "hi"}]) == ""
    assert "cut off" in caplog.text


def test_an_answer_cited_with_other_brackets_is_graded_as_correct(test_database, monkeypatch):
    """Regression test for the real failure: the AI wrote 【1】 and a correct answer was refused."""
    question = next(q for q in harness.load_questions(QUESTIONS) if q.id == "p05")

    def ai(messages):
        content = messages[1]["content"]
        for ref, text in re.findall(r"\[(\d+)\] \([^)]*\)\n(.*?)(?=\n\n\[\d+\] \(|\n\nQuestion:)", content, re.S):
            if all(harness.normalize(p) in harness.normalize(text) for p in question.evidence):
                return f"Not permitted without approval from the legal team\u3010{ref}\u3011."
        return "NOT_FOUND"

    monkeypatch.setattr(generation, "call_llm", ai)
    with harness.eval_database(CORPUS, 180, 30):
        e2e = harness.evaluate_end_to_end([question], delay=0)
    assert e2e["counts"] == {"correct": 1}


def test_an_uncited_answer_to_an_unanswerable_question_is_reported_not_hidden(test_database, monkeypatch):
    monkeypatch.setattr(settings, "min_similarity", -1.0)           # let every question reach the AI
    monkeypatch.setattr(generation, "call_llm", lambda messages: "Sure, 20 days.")     # an answer with no citation
    questions = [q for q in harness.load_questions(QUESTIONS) if not q.answerable]
    with harness.eval_database(CORPUS, 180, 30):
        e2e = harness.evaluate_end_to_end(questions, delay=0)
    assert e2e["unanswerable_refused_by"] == {"cutoff": 0, "ai_said_not_found": 0, "uncited_answer_blocked": len(questions)}
    assert len(e2e["blocked_answers"]) == len(questions)
    assert e2e["blocked_answers"][0]["raw_answer"] == "Sure, 20 days."
    text = render({**sample_report(), "end_to_end": {**e2e, "model": "m"}})
    assert "the AI tried to answer" in text and "Sure, 20 days." in text


def test_a_made_up_answer_in_another_bracket_style_is_now_caught(test_database, monkeypatch):
    """Before the citation fix, 【1】 made an invented answer look like a refusal."""
    monkeypatch.setattr(settings, "min_similarity", -1.0)
    monkeypatch.setattr(generation, "call_llm", lambda messages: "Sure, 20 days\u30101\u3011.")
    questions = [q for q in harness.load_questions(QUESTIONS) if not q.answerable]
    with harness.eval_database(CORPUS, 180, 30):
        e2e = harness.evaluate_end_to_end(questions, delay=0)
    assert e2e["counts"] == {"answered_anyway": len(questions)}
