from dataclasses import dataclass
import re
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.user import User
from app.services.access_control import apply_document_access_filters, get_access_control_audit_details
from app.services.embeddings import embed_text


@dataclass
class AuthorizedRetrievalResult:
    question: str
    results: list[tuple[DocumentChunk, Document]]
    allowed_classifications: list[str]
    source_filter: Optional[str]
    audit_details: str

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

def keyword_matches_question_terms(question: str, chunk: DocumentChunk, document: Document) -> bool:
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

def retrieve_authorized_chunks(
    db: Session,
    question: str,
    current_user: User,
    source: Optional[str] = None,
    limit: int = 3,
) -> AuthorizedRetrievalResult:
    cleaned_question = question.strip()

    if not cleaned_question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    seed_limit = max(limit, 8)
    keyword_limit = max(limit, 8)
    final_context_limit = limit

    query_embedding = embed_text(cleaned_question)

    query = (
        db.query(DocumentChunk, Document)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(DocumentChunk.embedding.is_not(None))
    )

    source_filter = source.strip() if source is not None else None

    if source is not None:
        if not source_filter:
            raise HTTPException(status_code=400, detail="Source cannot be empty")

        query = query.filter(Document.source == source_filter)

    query, allowed_classifications = apply_document_access_filters(
        query=query,
        db=db,
        current_user=current_user,
    )

    seed_results = (
        query
        .order_by(DocumentChunk.embedding.l2_distance(query_embedding))
        .limit(seed_limit)
        .all()
    )

    keyword_candidate_results = [
        (chunk, document)
        for chunk, document in query.all()
        if keyword_matches_question_terms(cleaned_question, chunk, document)
    ][:keyword_limit]

    seed_and_keyword_results = seed_results + keyword_candidate_results

    expanded_results_by_id: dict[int, tuple[DocumentChunk, Document]] = {
        chunk.id: (chunk, document)
        for chunk, document in seed_and_keyword_results
    }

    for chunk, document in seed_and_keyword_results:
        neighbor_results = (
            db.query(DocumentChunk, Document)
            .join(Document, DocumentChunk.document_id == Document.id)
            .filter(Document.id == document.id)
            .filter(
                DocumentChunk.chunk_index.between(
                    chunk.chunk_index - 1,
                    chunk.chunk_index + 1,
                )
            )
            .filter(Document.classification_level.in_(allowed_classifications))
        )

        if source_filter is not None:
            neighbor_results = neighbor_results.filter(Document.source == source_filter)

        for neighbor_chunk, neighbor_document in neighbor_results.all():
            expanded_results_by_id[neighbor_chunk.id] = (
                neighbor_chunk,
                neighbor_document,
            )

    results = sorted(
        expanded_results_by_id.values(),
        key=lambda result: (
            rerank_score(cleaned_question, result[0], result[1]),
            -abs(result[0].chunk_index),
        ),
        reverse=True,
    )[:final_context_limit]

    matched_filename_results = [
        result
        for result in results
        if filename_matches_question_phrase(cleaned_question, result[1])
    ]

    if len(matched_filename_results) >= 2:
        results = matched_filename_results

    access_control_audit_details = get_access_control_audit_details(
        db=db,
        current_user=current_user,
    )

    audit_details = (
        f"result_count={len(results)}; "
        f"{access_control_audit_details}; "
        f"source_filter={source_filter or 'none'}; "
        f"source_document_ids={','.join(str(document.id) for _, document in results)}; "
        f"source_classifications={','.join(document.classification_level for _, document in results)}; "
        f"top_chunk_ids={','.join(str(chunk.id) for chunk, _ in results)}; "
        f"seed_limit={seed_limit}; "
        f"keyword_limit={keyword_limit}; "
        f"final_context_limit={final_context_limit}"
    )

    return AuthorizedRetrievalResult(
        question=cleaned_question,
        results=results,
        allowed_classifications=allowed_classifications,
        source_filter=source_filter,
        audit_details=audit_details,
    )
