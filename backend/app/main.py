from fastapi import FastAPI
from sqlalchemy import text

from app.db.session import engine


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