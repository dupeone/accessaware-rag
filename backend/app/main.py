from fastapi import FastAPI

app = FastAPI(title="AccessAware RAG API", description="Secure AI data room for regulated documents.",  version="0.1.0",)

@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": "accessaware-rag-api",
        "version": "0.1.0",
    }

