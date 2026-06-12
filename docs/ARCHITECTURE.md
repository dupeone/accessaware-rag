# Architecture

## Purpose

AccessAware RAG is a backend-first Retrieval-Augmented Generation system for regulated or sensitive enterprise documents.

The core design goal is simple:

> Retrieve and send only authorized context to the model.

Authorization is part of the retrieval pipeline itself. It is not delegated to prompt instructions, answer filtering, or model behavior.

## Current stack

| Layer | Current implementation |
|---|---|
| API | FastAPI + Uvicorn |
| Database | PostgreSQL 16 |
| Vector search | pgvector, 1536-dimension embeddings |
| ORM / migrations | SQLAlchemy 2.0 + Alembic |
| Embeddings | OpenAI `text-embedding-3-small` behind a provider boundary |
| Answer model | OpenAI `gpt-4.1-mini` via Responses API |
| Containers | Docker Compose: `accessaware-api`, `accessaware-db` |
| Ingestion | `.txt`, `.docx`, and text-based `.pdf` |
| Tests / evals | Pytest, `smoke-test.ps1`, `eval-rich-demo.ps1` |

## System components

| Component | Responsibility |
|---|---|
| API routes | Expose health, document, upload, retrieval, RAG, and audit endpoints. |
| Text extraction service | Extract text from supported file formats. |
| Chunking service | Split extracted text into retrievable chunks and estimate token counts. |
| Embedding service | Generate chunk/query embeddings behind a provider boundary. |
| Access-control service | Apply clearance and document-grant rules consistently. |
| Retrieval service | Retrieve authorized candidates, expand neighbors, dedupe, and rerank. |
| Reranking service | Score authorized candidates with current heuristic logic. |
| LLM service | Generate grounded answers from authorized context only. |
| Audit service | Write safe operational metadata without logging sensitive content. |

## Main backend flow

```text
upload / seed document
  -> extract text
  -> chunk text
  -> estimate token count
  -> embed chunks
  -> store document + chunks + metadata
  -> write safe audit event

user question
  -> resolve current user from X-User-Email
  -> derive allowed classifications
  -> apply group/document grants
  -> retrieve authorized vector candidates
  -> add authorized keyword candidates
  -> expand neighbors within authorized documents
  -> dedupe candidates
  -> heuristic rerank
  -> build grounded answer context
  -> generate answer from authorized context only
  -> return answer + source metadata
  -> write safe audit metadata
```

## Data model snapshot

| Table / concept | Purpose |
|---|---|
| `documents` | Filename, content type, source, classification level, SHA-256 hash, timestamps. |
| `document_chunks` | Document FK, chunk index, chunk text, token count, embedding vector. |
| `users` | Prototype users with email, role, clearance level, active flag. |
| `groups` | Need-to-know groups such as benefits reviewers, Northwind reviewers, and security reviewers. |
| `user_groups` | User-to-group memberships. |
| `document_access_grants` | Direct user or group grants for specific documents. |
| `audit_events` | Safe operational metadata for uploads, retrieval, RAG, access denied, cleanup, and audit listing. |

## Endpoint snapshot

| Endpoint | Purpose | Access notes |
|---|---|---|
| `GET /health` | API health | Public local health check. |
| `GET /health/db` | Database health | Confirms DB connectivity. |
| `GET /health/vector` | pgvector health | Confirms vector extension availability. |
| `GET /documents` | List documents visible to current user | Uses classification + grant checks. |
| `GET /documents/{id}` | Read document detail/chunks | Uses classification + grant checks. |
| `POST /documents/upload` | Upload and ingest supported files | Requires user header; stores classification/source metadata. |
| `POST /ask/vector` | Return authorized retrieval candidates | Authorization before vector ranking. |
| `POST /ask/rag` | Return grounded answer and sources | Model sees authorized context only. |
| `GET /audit-events` | List audit events | Confidential/admin-only prototype endpoint. |

## Retrieval architecture

Current retrieval flow:

```text
authorized base query
  -> vector seed candidates
  -> keyword candidates
  -> neighbor expansion within authorized documents
  -> dedupe by chunk id
  -> heuristic rerank
  -> final context limit
```

Key rule:

> Candidate generation starts from an authorized base query.

The system must not retrieve all semantically similar chunks first and then ask the model to ignore unauthorized content.

## Ingestion architecture

Supported path:

```text
file upload
  -> validate supported type
  -> extract text
  -> normalize text
  -> chunk text
  -> estimate/populate token_count
  -> embed chunks
  -> store document/chunks
  -> write audit metadata
```

Supported formats:

- `.txt`
- `.docx`
- text-based `.pdf`

Deferred formats:

- scanned/image-only PDFs
- OCR-heavy documents
- legacy `.doc`
- spreadsheets/slides/tables

## Answer generation

The answer model receives:

- system instructions requiring grounded answers
- the user question
- authorized source chunks only
- source labels for citations

Expected behavior:

- answer only from authorized context
- cite sources
- say when authorized context is insufficient
- avoid outside knowledge

## Production evolution

The current system is intentionally backend-first and local-demo friendly. Production hardening should add:

- JWT/OIDC authentication
- trusted identity and group claims
- admin and break-glass roles separated from clearance
- stricter grant policy for non-public documents
- provider policy routing
- private/local embedding and answer generation options
- redaction/de-identification pipeline
- observability and tracing
- async/background ingestion
- admin UI for users, groups, grants, and audit review
