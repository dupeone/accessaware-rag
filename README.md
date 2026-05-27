# AccessAware RAG

AccessAware RAG is a prototype Retrieval-Augmented Generation system focused on one core security idea:

> A RAG system should only retrieve and send context to the language model that the current user is authorized to access.

The project demonstrates secure document ingestion, classification-aware retrieval, grounded answer generation, source citations, retrieval tuning, and privacy-conscious audit logging.

## Current Status

This is a local development prototype. It currently supports:

- FastAPI backend
- PostgreSQL with pgvector
- OpenAI embeddings
- OpenAI answer generation
- Plain text, Word, and text-based PDF document upload
- Text extraction for `.txt`, `.docx`, and text-extractable `.pdf` files
- Document chunking and embedding
- Token counts on uploaded chunks
- Source metadata on uploaded documents
- Classification metadata on documents
- User clearance-based retrieval filtering
- Grounded RAG answers with source metadata
- Vector search endpoint
- RAG answer endpoint
- Document listing endpoint
- Document deletion endpoint for confidential users
- Audit logging for document and question activity
- Neighbor chunk expansion and simple local reranking
- Hybrid retrieval first slice using authorized keyword candidates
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

This is a useful MVP model, but it is not a complete need-to-know authorization model.

Future work should add groups, roles, document grants, and ownership rules so retrieval requires both:

```text
classification allowed
AND
document relationship/grant allowed
```

## Supported File Types

Current ingestion support:

| File type | Status | Notes |
|---|---|---|
| `.txt` | Supported | Plain text extraction |
| `.docx` | Supported | Word paragraph extraction |
| `.pdf` | Supported with caveat | Text-based PDFs only |

Important PDF limitation:

> PDF support currently means text-extractable PDFs. Scanned/image-only PDFs require OCR and remain future scope.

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
- token count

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

Uploads a supported document file, extracts text, chunks it, embeds each chunk, stores document metadata, and writes an audit event.

Currently supported formats:

- `.txt`
- `.docx`
- text-based `.pdf`

Scanned/image-only PDFs are not supported yet. They require OCR and are future scope.

Current upload metadata includes:

- `classification_level`
- `source`

Example source values used in local testing:

```text
demo
upload
rich-demo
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
7. Add authorized keyword candidates.
8. Expand seed chunks to nearby chunks from the same authorized document.
9. Deduplicate expanded chunks.
10. Apply simple local reranking.
11. Return the final authorized context chunks.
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
The answer existed in a nearby chunk, but initial top-3 vector retrieval missed it.

Fix:
Neighbor expansion included the nearby chunk, and reranking promoted it.

Result:
The system correctly answered:
$2,000 per person, per year.
```

The internal-user access test still refused to expose the restricted Northwind Standard answer, confirming that retrieval-quality improvements did not bypass authorization.

## Reranking

The current reranker is simple and local. It boosts chunks based on:

- question term matches
- filename term matches
- exact phrase/entity matches
- dollar amounts for cost-related questions
- deductible mentions for deductible questions

This does not call another model. It is intended as a lightweight prototype reranker.

Future work may include stronger hybrid search, BM25-style keyword search, adaptive retrieval, or dedicated reranking models.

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
- Uploaded documents store `source` and `token_count`.
- Word document upload and RAG retrieval work.
- PDF upload, RAG retrieval, and restricted access enforcement work.

Recent local smoke-test checkpoint:

```text
Smoke tests passed.
```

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

Provider/model metadata is planned so the system can later answer questions such as:

```text
Which model or provider processed this request?
Was external model use allowed for this classification?
Should this workload have been routed to a private/local model?
```

## PHI and Provider Boundary

This prototype currently enforces authorization before retrieval, but answer generation still sends authorized retrieved context to the configured LLM provider.

For real regulated or PHI-capable use, access control is necessary but not sufficient. The system should add a provider boundary before production use with sensitive data.

Future production-oriented controls should include:

- local/private LLM support
- approved enterprise provider configuration
- classification-based model routing
- policy flags that block external LLM calls for PHI or highly sensitive material
- redaction or de-identification before chunking and embedding when required
- post-retrieval scrubbing before prompt construction when required

Target production rule:

```text
public/internal content may use an external provider only if configuration permits
restricted/confidential/PHI content should require a private/local provider or return a policy-blocked response
```

## Current Limitations

This is not production-ready yet.

Known limitations:

- Auth uses `X-User-Email` instead of JWTs.
- Clearance levels are hierarchical but do not yet enforce need-to-know.
- No group-based or document-grant authorization yet.
- Supported ingestion currently includes `.txt`, `.docx`, and text-based `.pdf`.
- Scanned/image-only PDFs are not supported yet because OCR is intentionally deferred.
- Chunking is still character-based.
- Hybrid keyword retrieval is still an early Python-side implementation.
- No background ingestion worker yet.
- No React UI yet.
- No audit-log listing API yet.
- No model/provider metadata in audit events yet.
- Smoke tests cover the core local demo flow, but broader automated test coverage is still limited.
- No deployment hardening yet.
- No PHI/private-model routing yet.
- No observability/OpenTelemetry yet.

## Planned Improvements

Near-term roadmap:

1. Light README and architecture/security documentation polish.
2. Add audit-log listing endpoint.
3. Add model/provider metadata to vector and RAG audit events.
4. Improve retrieval quality with adaptive authorized retrieval and broader eval coverage.
5. Add groups, user groups, and document access grants.
6. Add token-aware chunking with paragraph/sentence boundary awareness.
7. Add React demo UI.
8. Add PHI/private-model routing and provider policy controls.
9. Add OCR support for scanned/image-only PDFs.
10. Add observability/OpenTelemetry.

Retrieval and chunking roadmap:

- Keep current character-based chunking for now.
- Improve eval coverage before major retrieval changes.
- Add adaptive authorized retrieval so the system can expand candidates when filters remove too many results.
- Wrap the heuristic reranker behind an abstraction so future local/model rerankers can be added cleanly.
- Move from fixed character chunks to sentence-aware or paragraph-aware chunking.
- Later move toward token-aware chunking.
- Consider target chunk sizes around 512-1,024 tokens with 10-20% overlap.
- Add stronger hybrid vector + keyword retrieval.
- Improve reranking.

File ingestion roadmap:

- Preserve tables and section structure where possible.
- Consider background processing for large files.
- Track ingestion status.
- Add OCR/scanned-PDF support later if needed.

Access-control roadmap:

- Add groups.
- Add `user_groups`.
- Add `document_access_grants`.
- Support owner/group/role-based access.
- Require both clearance and document grant/relationship checks.
- Keep authorization filtering before vector ranking and before LLM calls.

UI roadmap:

- Add a simple React UI.
- Include user selector for demo users.
- Show document list.
- Upload `.txt`, `.docx`, and `.pdf` documents.
- Select classification.
- Ask RAG questions.
- Show grounded answer.
- Show source cards.
- Show classification badges.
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

For JSON POST requests in PowerShell, prefer `Invoke-RestMethod` with `ConvertTo-Json` rather than fragile `curl.exe -d $body` patterns.

## Safe Shutdown

Before stopping work:

```powershell
git status
```

Confirm:

```text
nothing to commit, working tree clean
```

Then stop containers:

```powershell
docker compose stop
```

## Current Project Story

AccessAware RAG is a learning-focused but realistic backend prototype for secure RAG.

The current system demonstrates:

```text
authorized retrieval before generation
classification-aware source filtering
grounded answers
safe fallback behavior
source citations
privacy-conscious auditability
realistic document ingestion
retrieval-quality improvement without weakening access control
```

The main engineering lesson so far:

> Secure RAG is not only about the prompt. The authorization boundary has to exist before retrieval results are sent to the model.
