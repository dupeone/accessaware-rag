import re

from app.models.document import Document
from app.models.document_chunk import DocumentChunk


def get_question_terms(question: str) -> list[str]:
    terms = re.findall(r"[a-zA-Z0-9$]+", question.lower())

    stop_words = {
        "what",
        "which",
        "when",
        "where",
        "who",
        "why",
        "how",
        "the",
        "for",
        "and",
        "are",
        "is",
        "does",
        "with",
        "from",
        "that",
        "this",
    }

    return [
        term
        for term in terms
        if len(term) >= 3 and term not in stop_words
    ]


def get_question_phrases(question: str) -> list[str]:
    terms = get_question_terms(question)

    phrases = []

    for index in range(len(terms) - 1):
        phrases.append(f"{terms[index]} {terms[index + 1]}")

    return phrases

def is_multi_document_question(question: str) -> bool:
    question_lower = question.lower()

    multi_doc_terms = [
        "compare",
        "difference",
        "differences",
        "between",
        "all",
        "both",
        "each",
        "overview",
        "summarize",
        "summary",
    ]

    return any(term in question_lower for term in multi_doc_terms)

def rerank_score(question: str, chunk: DocumentChunk, document: Document) -> int:
    question_lower = question.lower()
    content_lower = chunk.content.lower()
    filename_lower = document.filename.lower()

    terms = get_question_terms(question)
    phrases = get_question_phrases(question)

    score = 0

    for term in terms:
        if term in content_lower:
            score += 3

        if term in filename_lower:
            score += 1

    for phrase in phrases:
        phrase_with_underscore = phrase.replace(" ", "_")

        if phrase in content_lower:
            score += 12

        if phrase in filename_lower or phrase_with_underscore in filename_lower:
            score += 20

    money_question_terms = [
        "cost",
        "costs",
        "deductible",
        "copay",
        "copayment",
        "coinsurance",
        "premium",
        "maximum",
    ]

    if any(term in question_lower for term in money_question_terms):
        if re.search(r"\$[0-9]", chunk.content):
            score += 8

    if "deductible" in question_lower and "deductible" in content_lower:
        score += 8

    return score


def filename_matches_question_phrase(question: str, document: Document) -> bool:
    filename_lower = document.filename.lower()

    for phrase in get_question_phrases(question):
        phrase_with_underscore = phrase.replace(" ", "_")

        if phrase in filename_lower or phrase_with_underscore in filename_lower:
            return True

    return False


def keyword_matches_question_terms(
    question: str,
    chunk: DocumentChunk,
    document: Document,
) -> bool:
    content_lower = chunk.content.lower()
    filename_lower = document.filename.lower()

    terms = get_question_terms(question)
    phrases = get_question_phrases(question)

    for phrase in phrases:
        phrase_with_underscore = phrase.replace(" ", "_")

        if phrase in content_lower:
            return True

        if phrase in filename_lower or phrase_with_underscore in filename_lower:
            return True

    for term in terms:
        if term in content_lower or term in filename_lower:
            return True

    return False