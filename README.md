# AccessAware RAG

AccessAware RAG is a prototype Retrieval-Augmented Generation system focused on one core security idea:

> A RAG system should only retrieve and send context to the language model that the current user is authorized to access.

The project demonstrates document ingestion, classification-aware retrieval, grounded answer generation, source citations, retrieval tuning, and audit logging.

## Current Status

This is a local development prototype. It currently supports:

- FastAPI backend
- PostgreSQL with pgvector
- OpenAI embeddings
- OpenAI answer generation
- Text document upload
- Document chunking and embedding
- Classification metadata on documents
- User clearance-based retrieval filtering
- Grounded RAG answers with source metadata
- Vector search endpoint
- RAG answer endpoint
- Document listing endpoint
- Document deletion endpoint for confidential users
- Audit logging for document and question activity
- Neighbor chunk expansion and simple local reranking
- PowerShell smoke test script for the core local demo flow

The system is intentionally small enough to understand, but realistic enough to demonstrate important security and retrieval design choices.

## Why This Project Exists

Basic RAG systems often retrieve the most semantically relevant chunks without checking whether the user is allowed to see those chunks.

That creates a security problem:

```text
User asks question
-> vector search finds relevant restricted document
-> restricted content is sent to the model
-> model may expose sensitive information
```

AccessAware RAG changes the retrieval flow:

```text
User asks question
-> identify current user
-> determine allowed classifications
-> filter documents/chunks by authorization
-> rank only authorized chunks
-> send authorized context to the answer model
-> return answer with source metadata
-> write safe audit event
```

The model should never receive unauthorized document context.

## Current Classification Model

The prototype uses four classification levels:

```text
public
internal
restricted
confidential
```

Users have a clearance level. A user can access documents at or below their clearance.

| User Clearance | Allowed Classifications |
|---|---|
| public | public |
| internal | public, internal |
| restricted | public, internal, restricted |
| confidential | public, internal, restricted, confidential |

This is a useful MVP model, but it is not a complete need-to-know authorization model. Future work should add groups, roles, document grants, and ownership rules.

## Tech Stack

- Python
- FastAPI
- SQLAlchemy
- Alembic
- PostgreSQL
- pgvector
- Docker Compose
- OpenAI embeddings
- OpenAI Responses API
- PowerShell-friendly local development workflow

Dependency management uses `uv`.

This project intentionally does not use `requirements.txt`.

## Core Data Model

The current backend includes models for:

- `User`
- `Document`
- `DocumentChunk`
- `AuditEvent`

Documents store metadata such as:

- filename
- content type
- source
- classification level
- SHA-256 hash

Chunks store:

- document ID
- chunk index
- chunk text
- embedding vector
- optional token count placeholder

Audit events store safe operational metadata about important actions.

## Main API Endpoints

### Health

```http
GET /health
```

Basic API health check.

### Document Upload

```http
POST /documents/upload
```

Uploads a text document, chunks it, embeds each chunk, stores document metadata, and writes an audit event.

Current upload metadata includes:

- `classification_level`
- `source`

Example source values used in local testing:

```text
demo
upload
test-seed
```

### Document Listing

```http
GET /documents
```

Lists documents the current user is authorized to see.

Supports optional filtering by:

- `source`
- `classification_level`

### Document Delete

```http
DELETE /documents/{document_id}
```

Deletes a document by ID.

In this prototype, deletion requires a confidential user.

### Vector Ask

```http
POST /ask/vector
```

Returns authorized vector search results with source metadata.

### RAG Ask

```http
POST /ask/rag
```

Retrieves authorized context, generates a grounded answer, returns source metadata, and writes an audit event.

## Prototype Authentication

The current prototype uses an `X-User-Email` request header.

Example:

```powershell
-H "X-User-Email: restricted.user@example.com"
```

This is a development shortcut.

Future work should replace this with real authentication, likely JWT-based auth with claims used to resolve identity, clearance, groups, and grants.

## Retrieval Design

Current retrieval flow:

```text
1. Clean and validate the question.
2. Embed the question.
3. Resolve the current user.
4. Determine allowed classifications from user clearance.
5. Filter chunks by authorized documents before ranking.
6. Select top vector seed chunks.
7. Expand each seed chunk to nearby chunks from the same authorized document.
8. Deduplicate expanded chunks.
9. Apply simple local reranking.
10. Return the final authorized context chunks.
```

Current retrieval settings:

```text
seed_limit=3
final_context_limit=6
```

Neighbor expansion was added after a realistic failure case:

```text
Question:
What is the deductible for Northwind Standard?

Problem:
The answer existed in chunk 507, but initial top-3 vector retrieval missed it.

Fix:
Neighbor expansion included nearby chunk 507, and reranking promoted it.

Result:
The system correctly answered:
$2,000 per person, per year.
```

The internal-user access test still refused to expose the restricted Northwind Standard answer, confirming that retrieval-quality improvements did not bypass authorization.

## Reranking

The current reranker is simple and local. It boosts chunks based on:

- question term matches
- filename term matches
- dollar amounts for cost-related questions
- deductible mentions for deductible questions

This does not call another model. It is intended as a lightweight prototype reranker.

Future work may include stronger hybrid search, BM25-style keyword search, or dedicated reranking models.

## Demo Corpus

The current local demo corpus uses six synthetic documents with `source=demo`:

| Document | Classification |
|---|---|
| `Benefit_Options.txt` | internal |
| `employee_handbook.txt` | internal |
| `PerksPlus.txt` | internal |
| `role_library.txt` | restricted |
| `Northwind_Health_Plus_Benefits_Details.txt` | restricted |
| `Northwind_Standard_Benefits_Details.txt` | restricted |

Useful demo questions:

```text
What expenses are covered by PerksPlus?
```

```text
What is the deductible for Northwind Standard?
```

```text
What is the difference between Northwind Health Plus and Northwind Standard?
```

```text
What does the role library say about the CTO role?
```

## Example RAG Request

```powershell
$body = @{
  question = "What is the deductible for Northwind Standard?"
  source = "demo"
} | ConvertTo-Json

Invoke-RestMethod `
  -Method Post `
  -Uri "http://localhost:8000/ask/rag" `
  -Headers @{ "X-User-Email" = "restricted.user@example.com" } `
  -ContentType "application/json" `
  -Body $body | ConvertTo-Json -Depth 6
```

Expected behavior:

- Restricted user can answer from restricted Northwind documents.
- Internal user cannot access restricted Northwind detail documents.
- Unauthorized users receive a grounded fallback instead of restricted content.

## Smoke Tests

The repo includes a PowerShell smoke test script:

```powershell
.\scripts\smoke-test.ps1
```

On Windows, the local execution policy may block unsigned PowerShell scripts. Use a one-time execution policy bypass:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\smoke-test.ps1
```

The smoke test currently verifies:

- API health endpoint responds.
- Confidential user can list the six clean `source=demo` documents.
- Internal user can answer the PerksPlus demo question.
- Restricted user can answer the Northwind Standard deductible question.
- Internal user cannot access restricted Northwind detail sources.

## Audit Logging

The system writes audit events for important operations, including:

- document listing
- document upload
- document delete
- cleanup attempts
- vector questions
- RAG questions
- access denied events

Audit logs intentionally avoid storing sensitive content.

The audit log should not store:

- full user questions
- answer text
- retrieved chunk content
- embeddings
- full document content

Audit metadata can include safe operational fields such as:

- event type
- route
- user email
- user ID
- result count
- source filter
- source document IDs
- source classifications
- top chunk IDs
- provider/model metadata

## Current Limitations

This is not production-ready yet.

Known limitations:

- Auth uses `X-User-Email` instead of JWTs.
- Clearance levels are hierarchical but do not yet enforce need-to-know.
- No group-based or document-grant authorization yet.
- Upload currently focuses on `.txt` files.
- PDF parsing is not built into the upload pipeline yet.
- Chunking is still character-based.
- No background ingestion worker yet.
- No React UI yet.
- No audit-log listing API yet.
- Smoke tests cover the core local demo flow, but broader automated test coverage is still limited.
- No deployment hardening yet.

## Planned Improvements

Near-term roadmap:

1. Add audit-log listing endpoint.
2. Add groups, user groups, and document access grants.
3. Replace prototype header auth with JWT-based auth.
4. Improve chunking.
5. Add PDF ingestion.
6. Add a simple React UI.

Retrieval and chunking roadmap:

- Study the Azure Python RAG demo chunking approach.
- Review `azure-samples/azure-search-openai-demo`, especially `scripts/prepdocslib/textsplitter.py`.
- Move from fixed character chunks to sentence-aware or paragraph-aware chunking.
- Later move toward token-aware chunking.
- Consider target chunk sizes around 512-1,024 tokens with 10-20% overlap.
- Add hybrid vector + keyword retrieval.
- Improve reranking.

File ingestion roadmap:

- Add PDF ingestion.
- Preserve tables and section structure where possible.
- Consider background processing for large files.
- Track ingestion status.

Access-control roadmap:

- Add groups.
- Add `user_groups`.
- Add `document_access_grants`.
- Support owner/group/role-based access.
- Keep authorization filtering before vector ranking and before LLM calls.

UI roadmap:

- Add a simple React UI.
- Include user selector for demo users.
- Show document list.
- Upload documents.
- Ask RAG questions.
- Show answer sources.
- Show allowed classifications.
- Possibly show audit trail for confidential/admin users.

## Development Workflow Notes

Useful PowerShell commands:

```powershell
git status
```

```powershell
git --no-pager diff -- backend/app/main.py
```

```powershell
git --no-pager diff --unified=80 -- backend/app/main.py
```

```powershell
git diff --stat
```

`git --no-pager diff` is often easier to read in PowerShell than plain `git diff`.

## Current Project Story

AccessAware RAG is a learning-focused but realistic backend prototype for secure RAG.

The current system demonstrates:

```text
authorized retrieval before generation
classification-aware source filtering
grounded answers
safe fallback behavior
source citations
auditability
retrieval-quality improvement without weakening access control
```

The main engineering lesson so far:

> Secure RAG is not only about the prompt. The authorization boundary has to exist before retrieval results are sent to the model.




