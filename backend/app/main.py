import hashlib

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from sqlalchemy import text
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.db.session import engine, get_db
from app.models.document import Document
from app.models.document_chunk import DocumentChunk
from app.models.user import User
from app.services.embeddings import embed_text
from app.services.chunking import chunk_text
from app.services.audit import AuditEventCreate, write_audit_event
from app.services.llm import generate_answer

app = FastAPI(title="AccessAware RAG API", description="Secure AI data room for regulated documents.",  version="0.1.1",)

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


def get_allowed_classifications(clearance_level: str) -> list[str]:
    clearance_level = clearance_level.strip().lower()

    if clearance_level not in CLASSIFICATION_ORDER:
        raise HTTPException(
            status_code=403,
            detail="User has invalid clearance level",
        )

    clearance_index = CLASSIFICATION_ORDER.index(clearance_level)

    return CLASSIFICATION_ORDER[: clearance_index + 1]


def get_current_user(
    x_user_email: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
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
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if file.content_type != "text/plain":
        raise HTTPException(status_code=400, detail="Only text/plain .txt files are supported right now",)
    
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

    file_bytes = await file.read()

    if not file_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    try:
        text_content = file_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file must be valid UTF-8 text",
        )

    chunks = chunk_text(text_content)

    if not chunks:
        raise HTTPException(status_code=400, detail="No text chunks were created")

    document = Document(
        filename=file.filename or "uploaded.txt",
        content_type=file.content_type,
        source="upload",
        classification_level=classification_level,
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
            user_email=current_user.email,
            user_id=current_user.id,
            route="POST /documents/upload",
            details=(
                f"document_id={document.id}; "
                f"classification_level={document.classification_level}; "
                f"source={document.source}; "
                f"chunks_created={len(document_chunks)}"
            ),
        ),
    )

    return {
        "status": "ok",
        "document_id": document.id,
        "filename": document.filename,
        "content_type": document.content_type,
        "classification_level": document.classification_level,
        "sha256_hash": document.sha256_hash,
        "chunks_created": len(document_chunks),
    } 

@app.get("/documents")
def list_documents(
    source: str | None = None,
    classification_level: str | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Document)

    allowed_classifications = get_allowed_classifications(current_user.clearance_level)

    query = query.filter(Document.classification_level.in_(allowed_classifications))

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
            user_email=current_user.email,
            user_id=current_user.id,
            route="GET /documents",
            details=f"Returned {len(documents)} documents",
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
                "sha256_hash": document.sha256_hash,
                "created_at": document.created_at,
                "updated_at": document.updated_at,
            }
            for document in documents
        ],
    }

@app.get("/documents/{document_id}")
def get_document(document_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")

    allowed_classifications = get_allowed_classifications(current_user.clearance_level)

    if document.classification_level not in allowed_classifications:
        write_audit_event(
            db,
            AuditEventCreate(
                event_type="ACCESS_DENIED",
                status="denied",
                user_email=current_user.email,
                user_id=current_user.id,
                route="GET /documents/{document_id}",
                details=(
                    f"reason=document_classification_not_allowed; "
                    f"document_id={document.id}; "
                    f"document_classification={document.classification_level}; "
                    f"user_clearance={current_user.clearance_level}; "
                    f"allowed_classifications={','.join(allowed_classifications)}"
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
            user_email=current_user.email,
            user_id=current_user.id,
            route="GET /documents/{document_id}",
            details=(
                f"document_id={document.id}; "
                f"classification_level={document.classification_level}; "
                f"source={document.source}; "
                f"chunk_count={len(chunks)}"
            ),
        ),
    )

    return {
        "id": document.id,
        "filename": document.filename,
        "content_type": document.content_type,
        "source": document.source,
        "classification_level": document.classification_level,
        "chunks": [
            {
                "id": chunk.id,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
            }
            for chunk in chunks
        ],
    }

@app.delete("/documents/cleanup")
def cleanup_documents(
    source: str | None = None,
    classification_level: str | None = None,
    confirm: bool = False,
    current_user: User = Depends(get_current_user),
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
                user_email=current_user.email,
                user_id=current_user.id,
                route="DELETE /documents/cleanup",
                details=(
                    f"reason={reason}; "
                    f"confirm={confirm}; "
                    f"source_filter={source_filter or 'none'}; "
                    f"classification_level_filter={classification_filter or 'none'}; "
                    f"user_clearance={current_user.clearance_level}"
                ),
            ),
        )

    if current_user.clearance_level != "confidential":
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

    allowed_classifications = get_allowed_classifications(current_user.clearance_level)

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
            user_email=current_user.email,
            user_id=current_user.id,
            route="DELETE /documents/cleanup",
            details=(
                f"deleted_count={len(deleted_documents)}; "
                f"deleted_document_ids={','.join(str(document['id']) for document in deleted_documents)}; "
                f"deleted_classifications={','.join(document['classification_level'] for document in deleted_documents)}; "
                f"source_filter={source_filter or 'none'}; "
                f"classification_level_filter={classification_filter or 'none'}"
            ),
        ),
    )

    return {
        "status": "ok",
        "deleted_count": len(deleted_documents),
        "deleted_documents": deleted_documents,
    }

@app.delete("/documents/{document_id}")
def delete_document(document_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    
    if current_user.clearance_level != "confidential":
        write_audit_event(
            db,
            AuditEventCreate(
                event_type="ACCESS_DENIED",
                status="denied",
                user_email=current_user.email,
                user_id=current_user.id,
                route="DELETE /documents/{document_id}",
                details=(
                    f"reason=delete_requires_confidential_clearance; "
                    f"document_id={document.id}; "
                    f"document_classification={document.classification_level}; "
                    f"user_clearance={current_user.clearance_level}"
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
            user_email=current_user.email,
            user_id=current_user.id,
            route="DELETE /documents/{document_id}",
            details=(
                f"document_id={document_id}; "
                f"classification_level={document_classification}; "
                f"source={document_source}"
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
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    question = request.question.strip()

    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    query_embedding = embed_text(question)

    query = (
        db.query(DocumentChunk, Document)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(DocumentChunk.embedding.is_not(None))
    )

    if request.source is not None:
        source = request.source.strip()

        if not source:
            raise HTTPException(status_code=400, detail="Source cannot be empty")

        query = query.filter(Document.source == source)

    allowed_classifications = get_allowed_classifications(current_user.clearance_level)

    query = query.filter(Document.classification_level.in_(allowed_classifications))

    results = (
        query
        .order_by(DocumentChunk.embedding.l2_distance(query_embedding))
        .limit(3)
        .all()
    )

    source_filter = request.source.strip() if request.source is not None else None

    audit_details = (
        f"result_count={len(results)}; "
        f"allowed_classifications={','.join(allowed_classifications)}; "
        f"source_filter={source_filter or 'none'}; "
        f"source_document_ids={','.join(str(document.id) for _, document in results)}; "
        f"source_classifications={','.join(document.classification_level for _, document in results)}; "
        f"top_chunk_ids={','.join(str(chunk.id) for chunk, _ in results)}"
    )

    write_audit_event(
        db,
        AuditEventCreate(
            event_type="VECTOR_QUESTION_ASKED",
            user_email=current_user.email,
            user_id=current_user.id,
            route="POST /ask/vector",
            details=audit_details,
        ),
    )

    if not results:
        return {
            "question": question,
            "user": {
                "email": current_user.email,
                "clearance_level": current_user.clearance_level,
                "allowed_classifications": allowed_classifications,
            },
            "answer": "No embedded chunks found.",
            "sources": [],
        }

    top_chunk, top_document = results[0]

    return {
        "question": question,
        "user": {
            "email": current_user.email,
            "clearance_level": current_user.clearance_level,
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
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    question = request.question.strip()

    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    query_embedding = embed_text(question)

    query = (
        db.query(DocumentChunk, Document)
        .join(Document, DocumentChunk.document_id == Document.id)
        .filter(DocumentChunk.embedding.is_not(None))
    )

    if request.source is not None:
        source = request.source.strip()

        if not source:
            raise HTTPException(status_code=400, detail="Source cannot be empty")

        query = query.filter(Document.source == source)

    allowed_classifications = get_allowed_classifications(current_user.clearance_level)

    query = query.filter(Document.classification_level.in_(allowed_classifications))

    results = (
        query
        .order_by(DocumentChunk.embedding.l2_distance(query_embedding))
        .limit(3)
        .all()
    )

    source_filter = request.source.strip() if request.source is not None else None

    audit_details = (
        f"result_count={len(results)}; "
        f"allowed_classifications={','.join(allowed_classifications)}; "
        f"source_filter={source_filter or 'none'}; "
        f"source_document_ids={','.join(str(document.id) for _, document in results)}; "
        f"source_classifications={','.join(document.classification_level for _, document in results)}; "
        f"top_chunk_ids={','.join(str(chunk.id) for chunk, _ in results)}"
    )

    if not results:
        write_audit_event(
            db,
            AuditEventCreate(
                event_type="RAG_QUESTION_ASKED",
                user_email=current_user.email,
                user_id=current_user.id,
                route="POST /ask/rag",
                details=audit_details,
            ),
        )

        return {
            "question": question,
            "user": {
                "email": current_user.email,
                "clearance_level": current_user.clearance_level,
                "allowed_classifications": allowed_classifications,
            },
            "answer": "I do not have enough authorized source material to answer that.",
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
            user_email=current_user.email,
            user_id=current_user.id,
            route="POST /ask/rag",
            details=audit_details,
        ),
    )

    return {
        "question": question,
        "user": {
            "email": current_user.email,
            "clearance_level": current_user.clearance_level,
            "allowed_classifications": allowed_classifications,
        },
        "answer": answer,
        "sources": [
            {
                "citation": f"Source {index}",
                "document_id": document.id,
                "filename": document.filename,
                "source": document.source,
                "classification_level": document.classification_level,
                "chunk_id": chunk.id,
                "chunk_index": chunk.chunk_index,
            }
            for index, (chunk, document) in enumerate(results, start=1)
        ],
    }
