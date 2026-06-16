import hashlib

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.core.config import settings
from app.db.session import engine, get_db
from app.models.audit_event import AuditEvent
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.user import User
from app.services.access_control import (
    apply_document_access_filters_for_principal,
    can_principal_access_document,
    get_principal_access_control_audit_details,
)
from app.services.audit import AuditEventCreate, write_audit_event
from app.services.chunking import chunk_text, estimate_token_count
from app.services.document_text import extract_document_text
from app.services.embeddings import embed_text, EMBEDDING_MODEL
from app.services.llm import CHAT_MODEL, generate_answer
from app.services.principal import TrustedPrincipal, resolve_principal_from_user
from app.services.provider_policy import (
    OPERATION_EMBEDDING,
    PROVIDER_POLICY_MODE_ENFORCE,
    DocumentProviderPolicy,
    build_provider_policy_audit_report,
    evaluate_provider_policy,
)
from app.services.retrieval import retrieve_authorized_chunks

app = FastAPI(title="AccessAware RAG API", description="Secure AI data room for regulated documents.",  version="0.1.1",)

PROVIDER_POLICY_FALLBACK_ANSWER = (
    "Your authorized source material cannot be sent to the configured AI provider "
    "under the current provider policy."
)

class AskRequest(BaseModel):
    question: str
    source: str | None = None
    classification_level: str | None = None

CLASSIFICATION_ORDER = [
    "public",
    "internal",
    "restricted",
    "confidential",
]


def get_current_user(
    x_user_email: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if settings.auth_mode != "demo" or not settings.demo_auth_enabled:
        raise HTTPException(
            status_code=401,
            detail="Demo header authentication is disabled",
        )

    if x_user_email is None or not x_user_email.strip():
        raise HTTPException(
            status_code=401,
            detail="Missing X-User-Email header",
        )

    user = (
        db.query(User)
        .filter(User.email == x_user_email.strip().lower())
        .first()
    )

    if user is None:
        raise HTTPException(status_code=401, detail="User not found")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="User is inactive")

    return user

def get_current_principal(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TrustedPrincipal:
    try:
        return resolve_principal_from_user(
            db,
            current_user,
            auth_source="demo_header",
            subject=f"demo:{current_user.email.strip().lower()}",
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=403,
            detail="Unable to resolve trusted principal",
        ) from exc

def build_sources(results: list[tuple[DocumentChunk, Document]]) -> list[dict]:
    sources = []

    for index, (chunk, document) in enumerate(results, start=1):
        sources.append(
            {
                "citation": f"Source {index}",
                "document_id": document.id,
                "filename": document.filename,
                "source": document.source,
                "classification_level": document.classification_level,
                "chunk_id": chunk.id,
                "chunk_index": chunk.chunk_index,
            }
        )

    return sources

@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "accessaware-rag-api",
        "version": "0.1.1",
    }

@app.get("/health/db")
def database_health_check():
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1"))
        value = result.scalar_one()

    return {
        "status": "ok",
        "database": "connected",
        "result": value,
    }

@app.get("/health/vector")
def vector_health_check():
    with engine.connect() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        result = connection.execute(
            text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
        )
        value = result.scalar_one_or_none()

    return {
        "status": "ok" if value == "vector" else "error",
        "extension": value,
    }

@app.post("/documents/test")
def create_test_document(db: Session = Depends(get_db)):
    document = Document(
        filename="sample-policy.txt",
        content_type="text/plain",
        source="test-seed",
    )

    db.add(document)
    db.flush()

    chunks = [
        DocumentChunk(
            document_id=document.id,
            chunk_index=0,
            content="This is a sample access policy.",
        ),
        DocumentChunk(
            document_id=document.id,
            chunk_index=1,
            content="Only authorized users may view restricted documents.",
        ),
    ]

    db.add_all(chunks)
    db.commit()
    db.refresh(document)

    return {
        "status": "ok",
        "document_id": document.id,
        "chunks_created": len(chunks),
    }


@app.post("/documents/upload")
async def upload_document(
    file: UploadFile = File(...),
    classification_level: str = Form("internal"),
    source: str = Form("upload"),
    contains_phi: bool = Form(False),
    external_ai_approved: bool = Form(True),
    requires_local_processing: bool = Form(False),
    principal: TrustedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):

    classification_level = classification_level.strip().lower()
    source = source.strip().lower()

    if not source:
        raise HTTPException(status_code=400, detail="source cannot be empty")

    allowed_classification_levels = {
        "public",
        "internal",
        "restricted",
        "confidential",
    }

    if classification_level not in allowed_classification_levels:
        raise HTTPException(
            status_code=400,
            detail="classification_level must be one of: public, internal, restricted, confidential",
        )

    embedding_provider_policy_decision = evaluate_provider_policy(
        DocumentProviderPolicy(
            classification_level=classification_level,
            contains_phi=contains_phi,
            external_ai_approved=external_ai_approved,
            requires_local_processing=requires_local_processing,
        ),
        provider_mode=settings.ai_provider_mode,
        operation=OPERATION_EMBEDDING,
    )

    if (
        settings.provider_policy_mode == PROVIDER_POLICY_MODE_ENFORCE
        and not embedding_provider_policy_decision.allowed
    ):
        write_audit_event(
            db,
            AuditEventCreate(
                event_type="DOCUMENT_UPLOAD_BLOCKED",
                user_email=principal.email,
                user_id=principal.user_id,
                route="POST /documents/upload",
                details=(
                    f"filename={file.filename or 'uploaded.txt'}; "
                    f"classification_level={classification_level}; "
                    f"source={source}; "
                    f"contains_phi={str(contains_phi).lower()}; "
                    f"external_ai_approved={str(external_ai_approved).lower()}; "
                    f"requires_local_processing={str(requires_local_processing).lower()}; "
                    f"provider_policy_mode={settings.provider_policy_mode}; "
                    f"ai_provider_mode={settings.ai_provider_mode}; "
                    f"provider_policy_operation={OPERATION_EMBEDDING}; "
                    "provider_policy_allowed=false; "
                    f"provider_policy_reason={embedding_provider_policy_decision.reason}; "
                    "provider_policy_enforced=true; "
                    f"auth_source={principal.auth_source}; "
                    f"is_demo_identity={str(principal.is_demo_identity).lower()}"
                ),
            ),
        )

        raise HTTPException(
            status_code=403,
            detail=(
                "Document upload blocked by provider policy for embedding. "
                "This content is not eligible for the configured AI provider."
            ),
        )

    file_bytes = await file.read()

    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    text_content = extract_document_text(
        filename=file.filename or "",
        content_type=file.content_type,
        file_bytes=file_bytes,
    )

    chunks = chunk_text(text_content)

    if not chunks:
        raise HTTPException(status_code=400, detail="No text chunks were created")

    document = Document(
        filename=file.filename or "uploaded.txt",
        content_type=file.content_type,
        source=source,
        classification_level=classification_level,
        contains_phi=contains_phi,
        external_ai_approved=external_ai_approved,
        requires_local_processing=requires_local_processing,
        sha256_hash=hashlib.sha256(file_bytes).hexdigest(),
    )

    db.add(document)
    db.flush()

    document_chunks = []

    for index, chunk_content in enumerate(chunks):
        document_chunks.append(
            DocumentChunk(
                document_id=document.id,
                chunk_index=index,
                content=chunk_content,
                token_count=estimate_token_count(chunk_content),
                embedding=embed_text(chunk_content),
            )
        )

    db.add_all(document_chunks)
    db.commit()
    db.refresh(document)

    write_audit_event(
        db,
        AuditEventCreate(
            event_type="DOCUMENT_UPLOAD_SUCCEEDED",
            user_email=principal.email,
            user_id=principal.user_id,
            route="POST /documents/upload",
            details=(
                f"document_id={document.id}; "
                f"classification_level={document.classification_level}; "
                f"source={document.source}; "
                f"contains_phi={str(document.contains_phi).lower()}; "
                f"external_ai_approved={str(document.external_ai_approved).lower()}; "
                f"requires_local_processing={str(document.requires_local_processing).lower()}; "
                f"chunks_created={len(document_chunks)}; "
                f"provider_policy_mode={settings.provider_policy_mode}; "
                f"ai_provider_mode={settings.ai_provider_mode}; "
                f"provider_policy_operation={OPERATION_EMBEDDING}; "
                f"provider_policy_allowed={str(embedding_provider_policy_decision.allowed).lower()}; "
                f"provider_policy_reason={embedding_provider_policy_decision.reason}; "
                "provider_policy_enforced=false; "
                f"auth_source={principal.auth_source}; "
                f"is_demo_identity={str(principal.is_demo_identity).lower()}"
            ),
        ),
    )

    return {
        "status": "ok",
        "document_id": document.id,
        "filename": document.filename,
        "content_type": document.content_type,
        "source": document.source,
        "classification_level": document.classification_level,
        "contains_phi": document.contains_phi,
        "external_ai_approved": document.external_ai_approved,
        "requires_local_processing": document.requires_local_processing,
        "sha256_hash": document.sha256_hash,
        "chunks_created": len(document_chunks),
    }

@app.get("/documents")
def list_documents(
    source: str | None = None,
    classification_level: str | None = None,
    principal: TrustedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    query = db.query(Document)

    query, allowed_classifications = apply_document_access_filters_for_principal(
        query=query,
        db=db,
        principal=principal,
    )

    if source is not None:
        source = source.strip()

        if not source:
            raise HTTPException(status_code=400, detail="Source cannot be empty")

        query = query.filter(Document.source == source)

    if classification_level is not None:
        classification_level = classification_level.strip().lower()

        allowed_classification_levels = {
            "public",
            "internal",
            "restricted",
            "confidential",
        }

        if classification_level not in allowed_classification_levels:
            raise HTTPException(
                status_code=400,
                detail="classification_level must be one of: public, internal, restricted, confidential",
            )

        query = query.filter(Document.classification_level == classification_level)

    documents = query.order_by(Document.id).all()
    write_audit_event(
        db,
        AuditEventCreate(
            event_type="DOCUMENT_LISTED",
            user_email=principal.email,
            user_id=principal.user_id,
            route="GET /documents",
            details=(
                f"Returned {len(documents)} documents; "
                f"{get_principal_access_control_audit_details(principal)}"
            ),
        ),
    )

    return {
        "count": len(documents),
        "documents": [
            {
                "id": document.id,
                "filename": document.filename,
                "content_type": document.content_type,
                "source": document.source,
                "classification_level": document.classification_level,
                "contains_phi": document.contains_phi,
                "external_ai_approved": document.external_ai_approved,
                "requires_local_processing": document.requires_local_processing,
                "sha256_hash": document.sha256_hash,
                "created_at": document.created_at,
                "updated_at": document.updated_at,
            }
            for document in documents
        ],
    }

@app.get("/audit-events")
def list_audit_events(
    limit: int = Query(20, ge=1, le=100),
    event_type: str | None = None,
    principal: TrustedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    if principal.clearance_level != "confidential":
        write_audit_event(
            db,
            AuditEventCreate(
                event_type="AUDIT_EVENTS_ACCESS_DENIED",
                status="denied",
                user_email=principal.email,
                user_id=principal.user_id,
                route="GET /audit-events",
                details=(
                    f"reason=non_confidential_user; "
                    f"user_clearance={principal.clearance_level}; "
                    f"auth_source={principal.auth_source}; "
                    f"is_demo_identity={str(principal.is_demo_identity).lower()}; "
                    f"requested_event_type={event_type or 'none'}; "
                    f"requested_limit={limit}"
                ),
            ),
        )

        raise HTTPException(
            status_code=403,
            detail="Only confidential users can view audit events in this prototype",
        )

    query = db.query(AuditEvent)

    if event_type is not None:
        event_type = event_type.strip()

        if not event_type:
            raise HTTPException(status_code=400, detail="event_type cannot be empty")

        query = query.filter(AuditEvent.event_type == event_type)

    audit_events = (
        query
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(limit)
        .all()
    )

    return {
        "count": len(audit_events),
        "audit_events": [
            {
                "id": audit_event.id,
                "event_type": audit_event.event_type,
                "user_email": audit_event.user_email,
                "user_id": audit_event.user_id,
                "route": audit_event.route,
                "status": audit_event.status,
                "details": audit_event.details,
                "created_at": audit_event.created_at,
            }
            for audit_event in audit_events
        ],
    }

@app.get("/documents/{document_id}")
def get_document(
    document_id: int,
    principal: TrustedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")

    allowed_classifications = list(principal.allowed_classifications)

    if not can_principal_access_document(db, document, principal):
        write_audit_event(
            db,
            AuditEventCreate(
                event_type="ACCESS_DENIED",
                status="denied",
                user_email=principal.email,
                user_id=principal.user_id,
                route="GET /documents/{document_id}",
                details=(
                    f"reason=document_access_not_allowed; "
                    f"document_id={document.id}; "
                    f"document_classification={document.classification_level}; "
                    f"user_clearance={principal.clearance_level}; "
                    f"allowed_classifications={','.join(allowed_classifications)}; "
                    f"auth_source={principal.auth_source}; "
                    f"is_demo_identity={str(principal.is_demo_identity).lower()}"
                ),
            ),
        )

        raise HTTPException(
            status_code=403,
            detail="User is not allowed to view this document",
        )

    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document.id)
        .order_by(DocumentChunk.chunk_index)
        .all()
    )

    write_audit_event(
        db,
        AuditEventCreate(
            event_type="DOCUMENT_VIEWED",
            user_email=principal.email,
            user_id=principal.user_id,
            route="GET /documents/{document_id}",
            details=(
                f"document_id={document.id}; "
                f"classification_level={document.classification_level}; "
                f"source={document.source}; "
                f"chunk_count={len(chunks)}; "
                f"auth_source={principal.auth_source}; "
                f"is_demo_identity={str(principal.is_demo_identity).lower()}"
            ),
        ),
    )

    return {
        "id": document.id,
        "filename": document.filename,
        "content_type": document.content_type,
        "source": document.source,
        "classification_level": document.classification_level,
        "contains_phi": document.contains_phi,
        "external_ai_approved": document.external_ai_approved,
        "requires_local_processing": document.requires_local_processing,
        "chunks": [
            {
                "id": chunk.id,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "token_count": chunk.token_count,
            }
            for chunk in chunks
        ],
    }

@app.delete("/documents/cleanup")
def cleanup_documents(
    source: str | None = None,
    classification_level: str | None = None,
    confirm: bool = False,
    principal: TrustedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    source_filter = source.strip() if source is not None else None
    classification_filter = classification_level.strip().lower() if classification_level is not None else None

    def audit_cleanup_blocked(reason: str) -> None:
        write_audit_event(
            db,
            AuditEventCreate(
                event_type="CLEANUP_BLOCKED",
                status="denied",
                user_email=principal.email,
                user_id=principal.user_id,
                route="DELETE /documents/cleanup",
                details=(
                    f"reason={reason}; "
                    f"confirm={confirm}; "
                    f"source_filter={source_filter or 'none'}; "
                    f"classification_level_filter={classification_filter or 'none'}; "
                    f"user_clearance={principal.clearance_level}; "
                    f"auth_source={principal.auth_source}; "
                    f"is_demo_identity={str(principal.is_demo_identity).lower()}"
                ),
            ),
        )

    if principal.clearance_level != "confidential":
        audit_cleanup_blocked("non_confidential_user")
        raise HTTPException(
            status_code=403,
            detail="Only confidential users can run cleanup in this prototype",
        )

    if not confirm:
        audit_cleanup_blocked("missing_confirm")
        raise HTTPException(
            status_code=400,
            detail="Set confirm=true to cleanup matching documents",
        )

    if source is None and classification_level is None:
        audit_cleanup_blocked("missing_scope")
        raise HTTPException(
            status_code=400,
            detail="Provide source and/or classification_level so cleanup is scoped",
        )

    query = db.query(Document)

    allowed_classifications = list(principal.allowed_classifications)

    query = query.filter(Document.classification_level.in_(allowed_classifications))

    if source is not None:
        source = source.strip()

        if not source:
            audit_cleanup_blocked("empty_source")
            raise HTTPException(status_code=400, detail="Source cannot be empty")

        query = query.filter(Document.source == source)

    if classification_level is not None:
        classification_level = classification_level.strip().lower()

        allowed_classification_levels = {
            "public",
            "internal",
            "restricted",
            "confidential",
        }

        if classification_level not in allowed_classification_levels:
            audit_cleanup_blocked("invalid_classification_level")
            raise HTTPException(
                status_code=400,
                detail="classification_level must be one of: public, internal, restricted, confidential",
            )

        if classification_level not in allowed_classifications:
            audit_cleanup_blocked("classification_not_allowed")
            raise HTTPException(
                status_code=403,
                detail="User is not allowed to cleanup documents at this classification level",
            )

        query = query.filter(Document.classification_level == classification_level)

    documents = query.all()

    deleted_documents = [
        {
            "id": document.id,
            "filename": document.filename,
            "source": document.source,
            "classification_level": document.classification_level,
        }
        for document in documents
    ]

    for document in documents:
        db.delete(document)

    db.commit()

    write_audit_event(
        db,
        AuditEventCreate(
            event_type="CLEANUP_SUCCEEDED",
            user_email=principal.email,
            user_id=principal.user_id,
            route="DELETE /documents/cleanup",
            details=(
                f"deleted_count={len(deleted_documents)}; "
                f"deleted_document_ids={','.join(str(document['id']) for document in deleted_documents)}; "
                f"deleted_classifications={','.join(document['classification_level'] for document in deleted_documents)}; "
                f"source_filter={source_filter or 'none'}; "
                f"classification_level_filter={classification_filter or 'none'}; "
                f"auth_source={principal.auth_source}; "
                f"is_demo_identity={str(principal.is_demo_identity).lower()}"
            ),
        ),
    )

    return {
        "status": "ok",
        "deleted_count": len(deleted_documents),
        "deleted_documents": deleted_documents,
    }

@app.delete("/documents/{document_id}")
def delete_document(
    document_id: int,
    principal: TrustedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")

    if principal.clearance_level != "confidential":
        write_audit_event(
            db,
            AuditEventCreate(
                event_type="ACCESS_DENIED",
                status="denied",
                user_email=principal.email,
                user_id=principal.user_id,
                route="DELETE /documents/{document_id}",
                details=(
                    f"reason=delete_requires_confidential_clearance; "
                    f"document_id={document.id}; "
                    f"document_classification={document.classification_level}; "
                    f"user_clearance={principal.clearance_level}; "
                    f"auth_source={principal.auth_source}; "
                    f"is_demo_identity={str(principal.is_demo_identity).lower()}"
                ),
            ),
        )

        raise HTTPException(
            status_code=403,
            detail="Only confidential users can delete documents in this prototype",
        )

    document_classification = document.classification_level
    document_source = document.source

    db.delete(document)
    db.commit()

    write_audit_event(
        db,
        AuditEventCreate(
            event_type="DOCUMENT_DELETED",
            user_email=principal.email,
            user_id=principal.user_id,
            route="DELETE /documents/{document_id}",
            details=(
                f"document_id={document_id}; "
                f"classification_level={document_classification}; "
                f"source={document_source}; "
                f"auth_source={principal.auth_source}; "
                f"is_demo_identity={str(principal.is_demo_identity).lower()}"
            ),
        ),
    )

    return {
        "status": "ok",
        "document_id": document_id,
        "deleted": True,
    }

@app.post("/ask")
def ask_question(request: AskRequest, db: Session = Depends(get_db)):
    question = request.question.strip()

    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    chunks = (
        db.query(DocumentChunk)
        .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
        .all()
    )

    question_words = {
        word.lower().strip(".,?!:;\"'")
        for word in question.split()
        if len(word.strip(".,?!:;\"'")) >= 4
    }

    scored_chunks = []

    for chunk in chunks:
        content_lower = chunk.content.lower()

        matched_words = sorted(
            word
            for word in question_words
            if word in content_lower
        )

        score = len(matched_words)

        if score > 0:
            scored_chunks.append(
                {
                    "score": score,
                    "matched_words": matched_words,
                    "chunk": chunk,
                }
            )

    scored_chunks.sort(key=lambda item: item["score"], reverse=True)

    top_matches = scored_chunks[:3]

    if not top_matches:
        return {
            "question": question,
            "answer": "I could not find a relevant chunk in the indexed documents.",
            "sources": [],
        }

    answer = top_matches[0]["chunk"].content

    return {
        "question": question,
        "answer": answer,
        "sources": [
            {
                "document_id": match["chunk"].document_id,
                "chunk_id": match["chunk"].id,
                "chunk_index": match["chunk"].chunk_index,
                "score": match["score"],
                "matched_words": match["matched_words"],
                "content": match["chunk"].content,
            }
            for match in top_matches
        ],
    }


@app.post("/documents/test/embeddings")
def add_test_embeddings(db: Session = Depends(get_db)):
    chunks = (
        db.query(DocumentChunk)
        .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
        .all()
    )

    if not chunks:
        raise HTTPException(status_code=404, detail="No chunks found")

    for chunk in chunks:
        chunk.embedding = embed_text(chunk.content)

    db.commit()

    return {
        "status": "ok",
        "chunks_updated": len(chunks),
    }

@app.post("/ask/vector-test")
def ask_vector_test(request: AskRequest, db: Session = Depends(get_db)):
    query_embedding = embed_text(request.question)


    results = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.embedding.is_not(None))
        .order_by(DocumentChunk.embedding.l2_distance(query_embedding))
        .limit(3)
        .all()
    )

    if not results:
        return {
            "status": "ok",
            "answer": "No embedded chunks found.",
            "sources": [],
        }

    top_chunk = results[0]

    return {
        "status": "ok",
        "answer": top_chunk.content,
        "sources": [
            {
                "document_id": chunk.document_id,
                "chunk_id": chunk.id,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
            }
            for chunk in results
        ],
    }

@app.post("/ask/vector")
def ask_vector(
    request: AskRequest,
    principal: TrustedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    retrieval = retrieve_authorized_chunks(
        db=db,
        question=request.question,
        principal=principal,
        source=request.source,
        limit=3,
    )

    question = retrieval.question
    results = retrieval.results
    allowed_classifications = retrieval.allowed_classifications
    audit_details = retrieval.audit_details

    write_audit_event(
        db,
        AuditEventCreate(
            event_type="VECTOR_QUESTION_ASKED",
            user_email=principal.email,
            user_id=principal.user_id,
            route="POST /ask/vector",
            details=(
                f"{audit_details}; "
                f"provider=openai; "
                f"embedding_model={EMBEDDING_MODEL}; "
                f"seed_limit=3; final_context_limit=6"
            ),
        ),
    )

    if not results:
        return {
            "question": question,
            "user": {
                "email": principal.email,
                "clearance_level": principal.clearance_level,
                "allowed_classifications": allowed_classifications,
            },
            "answer": "No embedded chunks found.",
            "sources": [],
        }

    top_chunk, top_document = results[0]

    return {
        "question": question,
        "user": {
            "email": principal.email,
            "clearance_level": principal.clearance_level,
            "allowed_classifications": allowed_classifications,
        },
        "answer": top_chunk.content,
        "sources": [
            {
                "document_id": chunk.document_id,
                "filename": document.filename,
                "source": document.source,
                "classification_level": document.classification_level,
                "chunk_id": chunk.id,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
            }
            for chunk, document in results
        ],
    }

@app.post("/ask/rag")
def ask_rag(
    request: AskRequest,
    principal: TrustedPrincipal = Depends(get_current_principal),
    db: Session = Depends(get_db),
):
    retrieval = retrieve_authorized_chunks(
        db=db,
        question=request.question,
        principal=principal,
        source=request.source,
        limit=3,
    )

    question = retrieval.question
    results = retrieval.results
    allowed_classifications = retrieval.allowed_classifications
    audit_details = retrieval.audit_details
    provider_policy_report = build_provider_policy_audit_report(
        results,
        provider_policy_mode=settings.provider_policy_mode,
        ai_provider_mode=settings.ai_provider_mode,
    )
    provider_policy_audit_details = provider_policy_report.details

    if not results:
        write_audit_event(
            db,
            AuditEventCreate(
                event_type="RAG_QUESTION_ASKED",
                user_email=principal.email,
                user_id=principal.user_id,
                route="POST /ask/rag",
                details=(
                    f"{audit_details}; "
                    f"{provider_policy_audit_details}; "
                    f"provider=openai; "
                    f"embedding_model={EMBEDDING_MODEL}; "
                    f"answer_model={CHAT_MODEL}; "
                    f"seed_limit=3; final_context_limit=6"
                ),
            ),
        )

        return {
            "question": question,
            "user": {
                "email": principal.email,
                "clearance_level": principal.clearance_level,
                "allowed_classifications": allowed_classifications,
            },
            "answer": "I do not have enough authorized source material to answer that.",
            "sources": [],
        }

    if (
        settings.provider_policy_mode == PROVIDER_POLICY_MODE_ENFORCE
        and not provider_policy_report.allowed
    ):
        write_audit_event(
            db,
            AuditEventCreate(
                event_type="RAG_QUESTION_ASKED",
                user_email=principal.email,
                user_id=principal.user_id,
                route="POST /ask/rag",
                details=(
                    f"{audit_details}; "
                    f"{provider_policy_audit_details}; "
                    "provider_policy_enforced=true; "
                    f"provider=openai; "
                    f"embedding_model={EMBEDDING_MODEL}; "
                    f"answer_model={CHAT_MODEL}; "
                    f"seed_limit=3; final_context_limit=6"
                ),
            ),
        )

        return {
            "question": question,
            "user": {
                "email": principal.email,
                "clearance_level": principal.clearance_level,
                "allowed_classifications": allowed_classifications,
            },
            "answer": PROVIDER_POLICY_FALLBACK_ANSWER,
            "sources": [],
        }

    context_parts = []

    for index, (chunk, document) in enumerate(results, start=1):
        context_parts.append(
            (
                f"[Source {index}]\n"
                f"Document ID: {document.id}\n"
                f"Filename: {document.filename}\n"
                f"Classification: {document.classification_level}\n"
                f"Chunk ID: {chunk.id}\n"
                f"Chunk Index: {chunk.chunk_index}\n"
                f"Content:\n{chunk.content}"
            )
        )

    context = "\n\n---\n\n".join(context_parts)

    answer = generate_answer(question=question, context=context)

    write_audit_event(
        db,
        AuditEventCreate(
            event_type="RAG_QUESTION_ASKED",
            user_email=principal.email,
            user_id=principal.user_id,
            route="POST /ask/rag",
            details=(
                f"{audit_details}; "
                f"{provider_policy_audit_details}; "
                f"provider=openai; "
                f"embedding_model={EMBEDDING_MODEL}; "
                f"answer_model={CHAT_MODEL}; "
                f"seed_limit=3; final_context_limit=6"
            ),
        ),
    )

    return {
        "question": question,
        "user": {
            "email": principal.email,
            "clearance_level": principal.clearance_level,
            "allowed_classifications": allowed_classifications,
        },
        "answer": answer,
        "sources": build_sources(results),
    }
