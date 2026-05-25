from dataclasses import dataclass
import re
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.document_access_grant import DocumentAccessGrant
from app.models.document_chunk import DocumentChunk
from app.models.user import User
from app.models.user_group import UserGroup
from app.services.embeddings import embed_text

CLASSIFICATION_ORDER = [
    "public",
    "internal",
    "restricted",
    "confidential",
] 

@dataclass
class AuthorizedRetrievalResult:
    question: str
    results: list[tuple[DocumentChunk, Document]]
    allowed_classifications: list[str]
    source_filter: Optional[str]
    audit_details: str


def get_allowed_classifications(clearance_level: str) -> list[str]:
    clearance_level = clearance_level.strip().lower()

    if clearance_level not in CLASSIFICATION_ORDER:
        raise HTTPException(
            status_code=403,
            detail="User has invalid clearance level",
        )

    clearance_index = CLASSIFICATION_ORDER.index(clearance_level)

    return CLASSIFICATION_ORDER[: clearance_index + 1]

def get_user_group_ids(db: Session, user: User) -> list[int]:
    user_groups = (
        db.query(UserGroup)
        .filter(UserGroup.user_id == user.id)
        .all()
    )

    return [user_group.group_id for user_group in user_groups]


def apply_document_access_filters(query, db: Session, current_user: User):
    allowed_classifications = get_allowed_classifications(current_user.clearance_level)

    query = query.filter(Document.classification_level.in_(allowed_classifications))

    if current_user.clearance_level == "confidential":
        return query, allowed_classifications

    user_group_ids = get_user_group_ids(db, current_user)

    granted_document_ids = (
        db.query(DocumentAccessGrant.document_id)
        .filter(
            DocumentAccessGrant.grant_type == "read",
            or_(
                DocumentAccessGrant.user_id == current_user.id,
                DocumentAccessGrant.group_id.in_(user_group_ids),
            ),
        )
    )

    restricted_by_grants_document_ids = db.query(DocumentAccessGrant.document_id)

    query = query.filter(
        or_(
            ~Document.id.in_(restricted_by_grants_document_ids),
            Document.id.in_(granted_document_ids),
        )
    )

    return query, allowed_classifications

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


def rerank_score(question: str, chunk: DocumentChunk, document: Document) -> int:
    question_lower = question.lower()
    content_lower = chunk.content.lower()
    filename_lower = document.filename.lower()

    terms = get_question_terms(question)

    score = 0

    for term in terms:
        if term in content_lower:
            score += 3

        if term in filename_lower:
            score += 1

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
        .limit(limit)
        .all()
    )

    expanded_results_by_id: dict[int, tuple[DocumentChunk, Document]] = {
        chunk.id: (chunk, document)
        for chunk, document in seed_results
    }

    for chunk, document in seed_results:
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
    )[: max(limit, 6)]

    audit_details = (
        f"result_count={len(results)}; "
        f"allowed_classifications={','.join(allowed_classifications)}; "
        f"source_filter={source_filter or 'none'}; "
        f"source_document_ids={','.join(str(document.id) for _, document in results)}; "
        f"source_classifications={','.join(document.classification_level for _, document in results)}; "
        f"top_chunk_ids={','.join(str(chunk.id) for chunk, _ in results)}"
    )

    return AuthorizedRetrievalResult(
        question=cleaned_question,
        results=results,
        allowed_classifications=allowed_classifications,
        source_filter=source_filter,
        audit_details=audit_details,
    )
