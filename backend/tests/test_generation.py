from app.generation import build_messages, describe_source, is_not_found, map_citations, normalize_citation_markers
from app.retrieval import RetrievedChunk, build_or_tsquery


def make_chunk(text="Employees get 20 days of leave.", page=2, section="Leave Policy", title="Handbook"):
    return RetrievedChunk(
        chunk_id=1, document_id="doc-1", doc_title=title, filename="handbook.pdf", text=text,
        page=page, section=section, similarity=0.61, fused_score=0.03,
        vector_rank=1, keyword_rank=2,
    )


# ----- keyword query -----

def test_or_query_drops_filler_and_joins_with_or():
    q = build_or_tsquery("How many days of annual leave do employees get?")
    assert q == "days | annual | leave | employees"


def test_or_query_removes_special_characters():
    q = build_or_tsquery("what's the policy; drop table users -- ?")
    assert ";" not in q and "'" not in q and "-" not in q


def test_or_query_empty_for_only_filler():
    assert build_or_tsquery("what is the?") == ""


# ----- prompt -----

def test_prompt_numbers_passages_and_shows_page():
    msgs = build_messages("How many days?", [make_chunk(), make_chunk(page=None, section=None)])
    user = msgs[1]["content"]
    assert "[1] (Handbook, page 2" in user
    assert "[2] (Handbook)" in user
    assert "Question: How many days?" in user
    assert "NOT_FOUND" in msgs[0]["content"]


def test_describe_source_with_page_and_section():
    assert describe_source(make_chunk()) == 'Handbook, page 2, section "Leave Policy"'


# ----- not found detection -----

def test_not_found_variants():
    assert is_not_found("NOT_FOUND")
    assert is_not_found("  not_found.\n")
    assert is_not_found('"NOT_FOUND"')
    assert not is_not_found("Employees get 20 days [1].")


# ----- citation mapping -----

def test_valid_citations_are_mapped_with_page():
    answer, cites = map_citations("Employees get 20 days of leave [1].", [make_chunk()])
    assert answer == "Employees get 20 days of leave [1]."
    assert len(cites) == 1
    assert cites[0]["ref"] == 1 and cites[0]["page"] == 2 and cites[0]["title"] == "Handbook"


def test_invalid_citation_numbers_are_removed():
    answer, cites = map_citations("Twenty days [1]. Also something [7].", [make_chunk()])
    assert "[7]" not in answer
    assert [c["ref"] for c in cites] == [1]


def test_comma_separated_citations():
    chunks = [make_chunk(), make_chunk(page=3)]
    answer, cites = map_citations("Both agree [1, 2].", chunks)
    assert "[1, 2]" in answer
    assert [c["ref"] for c in cites] == [1, 2]


def test_answer_without_citations_has_no_sources():
    _, cites = map_citations("Employees get 20 days of leave.", [make_chunk()])
    assert cites == []


def test_long_snippets_are_shortened():
    _, cites = map_citations("Yes [1].", [make_chunk(text="word " * 100)])
    assert len(cites[0]["snippet"]) <= 203


# ----- other citation styles (a real model wrote 【1】 and the answer was wrongly refused) -----

def test_lenticular_brackets_are_accepted_as_citations():
    # the exact text a real model produced
    text = "Working from another country is not permitted unless you obtain approval from the legal team【1】."
    answer, cites = map_citations(text, [make_chunk()])
    assert answer.endswith("legal team[1].")
    assert [c["ref"] for c in cites] == [1]


def test_other_bracket_styles_are_rewritten_to_plain_brackets():
    assert normalize_citation_markers("A【1】 B【2, 3】") == "A[1] B[2, 3]"
    assert normalize_citation_markers("A【1†source】 B【2†L5-L9】") == "A[1] B[2]"
    assert normalize_citation_markers("A［1］") == "A[1]"
    assert normalize_citation_markers("A[1†source]") == "A[1]"


def test_ordinary_text_in_brackets_is_left_alone():
    text = "See 【Note】 and [draft] and 【2024 budget】 and (1)."
    assert normalize_citation_markers(text) == text


def test_invalid_numbers_in_other_styles_are_still_removed():
    answer, cites = map_citations("True【1】 but not this【9】.", [make_chunk()])
    assert "[9]" not in answer and "9" not in answer
    assert [c["ref"] for c in cites] == [1]


def test_prompt_asks_for_plain_brackets():
    assert "plain square brackets" in build_messages("Q?", [make_chunk()])[0]["content"]
