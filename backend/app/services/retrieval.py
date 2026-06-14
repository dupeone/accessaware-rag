from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.services.access_control import (
    apply_document_access_filters_for_principal,
    get_principal_access_control_audit_details,
)
from app.services.embeddings import embed_text
from app.services.principal import TrustedPrincipal
from app.services.reranking import (
    filename_matches_question_phrase,
    keyword_matches_question_terms,
    rerank_score,
    is_multi_document_question,
)

@dataclass
class AuthorizedRetrievalResult:
    question: str
    results: list[tuple[DocumentChunk, Document]]
    allowed_classifications: list[str]
    source_filter: Optional[str]
    audit_details: str

def retrieve_authorized_chunks(
    db: Session,
    question: str,
    principal: TrustedPrincipal,
    source: Optional[str] = None,
    limit: int = 3,
) -> AuthorizedRetrievalResult:
    cleaned_question = question.strip()

    if not cleaned_question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    seed_limit = max(limit, settings.retrieval_seed_limit)
    keyword_limit = max(limit, settings.retrieval_keyword_limit)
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

    query, allowed_classifications = apply_document_access_filters_for_principal(
        query=query,
        db=db,
        principal=principal,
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

    if (
        len(matched_filename_results) >= 2
        and not is_multi_document_question(cleaned_question)
    ):
        results = matched_filename_results

    access_control_audit_details = get_principal_access_control_audit_details(
        principal=principal,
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
