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
| Embeddings | OpenAI `text-embedding-3-small`; upload-time provider policy can observe or enforce before embedding |
| Answer model | OpenAI `gpt-4.1-mini` via Responses API; RAG answer-generation provider policy can observe or enforce before model calls |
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
| Provider-policy service | Evaluate whether authorized content is allowed for external, enterprise, or local AI processing by operation type. |

## Main backend flow

```text
upload / seed document
  -> validate request metadata
  -> evaluate provider policy for operation=embedding
  -> if enforce mode blocks, audit and stop before file read/extraction/chunking/embedding/storage
  -> extract text
  -> chunk text
  -> estimate token count
  -> embed chunks
  -> store document + chunks + metadata
  -> write safe audit event

user question
  -> resolve demo/local identity from X-User-Email when demo auth is enabled
  -> build server-side TrustedPrincipal
  -> derive allowed classifications and group memberships from TrustedPrincipal
  -> apply classification and group/document grant filters
  -> retrieve authorized vector candidates only
  -> add authorized keyword candidates only
  -> expand neighbors within authorized documents
  -> dedupe candidates
  -> heuristic rerank authorized candidates
  -> build grounded answer context from authorized chunks only
  -> evaluate provider/data-egress policy for answer_generation
  -> generate answer from authorized context only when allowed, or return safe fallback in enforce mode
  -> return answer + source metadata
  -> write safe audit metadata, including provider-policy decision details
```

## Data model snapshot

| Table / concept | Purpose |
|---|---|
| `documents` | Filename, content type, source, classification level, provider-policy flags, SHA-256 hash, timestamps. |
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
| `GET /documents` | List documents visible to current principal | Uses TrustedPrincipal classification + grant checks. |
| `GET /documents/{id}` | Read document detail/chunks | Uses TrustedPrincipal classification + grant checks; prevents direct-ID bypass. |
| `POST /documents/upload` | Upload and ingest supported files | Requires TrustedPrincipal; evaluates embedding provider policy before content processing; stores classification, source, and provider-policy metadata when allowed. |
| `POST /ask/vector` | Return authorized retrieval candidates | Authorization before vector ranking. |
| `POST /ask/rag` | Return grounded answer and sources | Model sees authorized context only; provider policy is observed or enforced before answer generation. |
| `GET /audit-events` | List audit events | Confidential/admin-only prototype endpoint. |

## Provider / data-egress policy boundary

Authorization answers:

```text
Can this TrustedPrincipal retrieve this document?
```

Provider policy answers:

```text
Can this authorized document be processed by this AI provider for this operation?
```

Current document policy fields:

| Field | Meaning |
|---|---|
| `contains_phi` | Document contains PHI or PHI-like regulated data. |
| `external_ai_approved` | Document is approved for external AI processing, subject to stricter rules. |
| `requires_local_processing` | Document must use local/private/on-prem processing. |

Current provider modes:

```text
external
enterprise
local
```

Current operation types:

```text
embedding
answer_generation
reranking
```

Current behavior supports observe/enforce policy modes for two model-provider egress points:

```text
upload-time embedding
  -> evaluate provider policy from declared document metadata
  -> observe mode: continue ingestion and audit the decision
  -> enforce mode: block before file read, text extraction, chunking, embedding, or storage

RAG answer generation
  -> dedupe source documents from authorized retrieval results
  -> evaluate provider policy for answer_generation using configured ai_provider_mode
  -> observe mode: answer normally and audit the decision
  -> enforce mode: return safe fallback without calling the answer model
```

Example observed audit result for a confidential source document:

```text
provider_policy_mode=observe
ai_provider_mode=external
provider_policy_operation=answer_generation
provider_policy_allowed=false
provider_policy_reasons=confidential_external_ai_blocked
provider_policy_document_ids=27
```

Provider routing, local/private model implementations, redaction, and de-identification are future work.

## Authorization boundary

Current demo/local identity still starts with `X-User-Email`, but endpoints and retrieval should not make authorization decisions directly from that raw header.

Current boundary:

```text
X-User-Email
  -> get_current_user()
  -> get_current_principal()
  -> resolve_principal_from_user()
  -> TrustedPrincipal
  -> endpoint authorization + retrieval authorization
```

`TrustedPrincipal` carries the user ID, subject/email, role, clearance, allowed classifications, group IDs, auth source, and demo-identity flag. This keeps the production path clean: JWT/OIDC can later resolve into the same principal shape without rewriting endpoint and retrieval authorization logic.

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
  -> validate request metadata
  -> evaluate provider policy for operation=embedding
  -> block in enforce mode before content processing if disallowed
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
- provider routing
- local/private embedding and answer generation options
- redaction/de-identification pipeline
- observability and tracing
- async/background ingestion
- admin UI for users, groups, grants, and audit review
