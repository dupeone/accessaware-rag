# Architecture

## Purpose

AccessAware RAG is a backend-first RAG system designed around secure document retrieval.

The core architectural goal is simple:

> Retrieve and send only authorized context to the model.

This makes authorization part of the retrieval pipeline, not a prompt instruction or post-processing step.

## System components

| Component | Responsibility |
|---|---|
| FastAPI API | Exposes health, document, upload, retrieval, RAG, and audit endpoints. |
| PostgreSQL | Stores documents, chunks, users, groups, grants, and audit events. |
| pgvector | Stores chunk embeddings and supports vector similarity search. |
| SQLAlchemy | ORM layer for models and query construction. |
| Alembic | Database migrations. |
| Embedding service | Provider boundary for generating embeddings. |
| Text extraction service | Extracts text from `.txt`, `.docx`, and text-based `.pdf` uploads. |
| Chunking service | Splits extracted document text into retrievable chunks. |
| Access-control service | Applies clearance and grant rules consistently. |
| Retrieval service | Retrieves authorized chunks, expands neighbors, reranks, and returns context candidates. |
| LLM service | Generates grounded answers from authorized context. |
| Audit service | Writes safe operational metadata. |

## Main backend flow

```text
upload / seed document
  -> extract text
  -> chunk text
  -> embed chunks
  -> store document + chunks + metadata

user asks question
  -> resolve current user
  -> apply classification filter
  -> apply document grant filter
  -> retrieve authorized chunks only
  -> expand/rerank authorized candidates
  -> build grounded answer context
  -> generate answer
  -> return answer + source metadata
  -> write safe audit event
```

## Data model snapshot

| Concept | Notes |
|---|---|
| `documents` | Filename, content type, source, classification level, hash, timestamps. |
| `document_chunks` | Document FK, chunk index, content, token count, vector embedding. |
| `users` | Prototype users with email, role, clearance level, active flag. |
| `groups` | Need-to-know group containers. |
| `user_groups` | User-to-group membership. |
| `document_access_grants` | Document grants to users or groups. |
| `audit_events` | Safe metadata for document and RAG events. |

## Dependency direction

A clean version of the dependency shape is:

```text
API routes
  -> services
      -> models/db queries
      -> provider boundaries
  -> schemas
```

Important service boundaries:

- `services/access_control.py` owns authorization logic.
- `services/retrieval.py` owns retrieval orchestration.
- `services/reranking.py` owns heuristic ranking/scoring logic.
- `services/document_text.py` owns file text extraction.
- `services/embeddings.py` owns embedding-provider calls.
- `services/llm.py` owns answer-generation calls.
- `services/audit.py` owns audit writes.

## Why the access-control service matters

Document listing, vector retrieval, and RAG answer generation should not each invent their own permission logic.

A shared access-control service reduces security drift.

Applied consistently, the same authorization gate protects:

- `GET /documents`
- `GET /documents/{id}`
- `POST /ask/vector`
- `POST /ask/rag`

## Retrieval architecture

Current retrieval pipeline:

```text
authorized base query
  -> vector seed candidates
  -> keyword candidates
  -> neighbor expansion within authorized documents
  -> dedupe by chunk id
  -> heuristic rerank
  -> optional filename phrase pruning for specific questions
  -> final context limit
```

The key detail is that candidate generation starts from an authorized base query.

The system should not retrieve every chunk and ask the model to ignore unauthorized content.

## Ingestion architecture

Supported ingestion path:

```text
file upload
  -> validate supported format
  -> extract text
  -> normalize text
  -> chunk text
  -> estimate/populate token count
  -> embed chunks
  -> store document and chunks
  -> write safe audit event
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

## Answer generation architecture

The answer model receives a prompt containing:

- system instructions requiring grounded answers
- the user's question
- authorized source chunks only
- source labels for citation

Expected answer behavior:

- answer only from authorized context
- cite sources
- say when authorized context is insufficient
- avoid outside knowledge

## Audit architecture

Audit events record safe operational metadata:

- event type
- user email/user id
- route/status
- result count
- source filter
- allowed classifications
- source document ids/classifications
- top chunk ids
- provider/model metadata
- retrieval limits
- access-control mode
- denied reason

Avoid logging:

- raw prompts/questions when policy treats them as sensitive
- generated answers
- chunk text
- full document text
- embeddings
- PHI/PII/secrets

## Production evolution

The current architecture is intentionally backend-first and local-demo friendly.

Production hardening would add:

- JWT/OIDC authentication
- trusted identity/group claims
- separate admin and break-glass roles
- provider policy routing
- private/local embedding and answer generation
- redaction/de-identification pipeline
- observability and tracing
- async/background ingestion
- admin UI for users/groups/grants/audits
