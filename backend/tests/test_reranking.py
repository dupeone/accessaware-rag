from types import SimpleNamespace

from app.services.reranking import (
    filename_matches_question_phrase,
    get_question_phrases,
    get_question_terms,
    keyword_matches_question_terms,
    rerank_score,
    is_multi_document_question,
)


def make_chunk(content: str):
    return SimpleNamespace(content=content)


def make_document(filename: str):
    return SimpleNamespace(filename=filename)


def test_get_question_terms_removes_common_stop_words():
    terms = get_question_terms("What is the deductible for Northwind Plus?")

    assert terms == ["deductible", "northwind", "plus"]


def test_get_question_phrases_builds_adjacent_term_phrases():
    phrases = get_question_phrases("What is the deductible for Northwind Plus?")

    assert phrases == ["deductible northwind", "northwind plus"]


def test_filename_matches_question_phrase_handles_underscores():
    document = make_document("Northwind_Plus_Benefits.txt")

    assert filename_matches_question_phrase(
        "What is the deductible for Northwind Plus?",
        document,
    )


def test_keyword_matches_question_terms_finds_filename_phrase():
    chunk = make_chunk("This chunk does not mention the plan name.")
    document = make_document("Northwind_Standard_Benefits.txt")

    assert keyword_matches_question_terms(
        "What is the deductible for Northwind Standard?",
        chunk,
        document,
    )


def test_keyword_matches_question_terms_returns_false_without_match():
    chunk = make_chunk("General employee handbook information.")
    document = make_document("Employee_Handbook.txt")

    assert not keyword_matches_question_terms(
        "What is the deductible for Northwind Plus?",
        chunk,
        document,
    )


def test_rerank_score_boosts_money_chunks_for_deductible_questions():
    money_chunk = make_chunk("The annual deductible is $1,000 per person.")
    plain_chunk = make_chunk("The plan has general benefit information.")
    document = make_document("Northwind_Plus_Benefits.txt")

    money_score = rerank_score(
        "What is the deductible for Northwind Plus?",
        money_chunk,
        document,
    )
    plain_score = rerank_score(
        "What is the deductible for Northwind Plus?",
        plain_chunk,
        document,
    )

    assert money_score > plain_score


def test_rerank_score_boosts_exact_filename_phrase():
    chunk = make_chunk("General benefit information.")
    matching_document = make_document("Northwind_Plus_Benefits.txt")
    non_matching_document = make_document("Benefits_Overview.txt")

    matching_score = rerank_score(
        "What is the deductible for Northwind Plus?",
        chunk,
        matching_document,
    )
    non_matching_score = rerank_score(
        "What is the deductible for Northwind Plus?",
        chunk,
        non_matching_document,
    )

    assert matching_score > non_matching_score

    
def test_is_multi_document_question_detects_broad_questions():
    assert is_multi_document_question("Compare Northwind Standard and Northwind Plus deductibles")
    assert is_multi_document_question("What are the differences between these plans?")
    assert is_multi_document_question("Summarize all available benefit documents")


def test_is_multi_document_question_ignores_specific_questions():
    assert not is_multi_document_question("What is the Northwind Standard deductible?")
    assert not is_multi_document_question("What is the renewal risk?")
