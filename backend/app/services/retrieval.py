from dataclasses import dataclass
from typing import Optional

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.user import User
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

    allowed_classifications = get_allowed_classifications(current_user.clearance_level)

    query = query.filter(Document.classification_level.in_(allowed_classifications))

    results = (
        query
        .order_by(DocumentChunk.embedding.l2_distance(query_embedding))
        .limit(limit)
        .all()
    )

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
