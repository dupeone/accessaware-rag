from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import engine, get_db
from app.models.document import Document
from app.models.document_chunk import DocumentChunk


app = FastAPI(title="AccessAware RAG API", description="Secure AI data room for regulated documents.",  version="0.1.1",)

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


@app.get("/documents/{document_id}")
def get_document(document_id: int, db: Session = Depends(get_db)):
    document = (
        db.query(Document)
        .filter(Document.id == document_id)
        .first()
    )

    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")

    chunks = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.document_id == document.id)
        .order_by(DocumentChunk.chunk_index)
        .all()
    )

    return {
        "id": document.id,
        "filename": document.filename,
        "content_type": document.content_type,
        "source": document.source,
        "chunks": [
            {
                "id": chunk.id,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
            }
            for chunk in chunks
        ],
    }