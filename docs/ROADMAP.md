# Roadmap and Limitations

## Current status

AccessAware RAG is a strong backend prototype for secure, access-aware retrieval over regulated enterprise documents.

Done:

- Dockerized FastAPI + PostgreSQL/pgvector backend
- real embeddings
- `.txt`, `.docx`, and text-based `.pdf` ingestion
- chunking with token-count metadata
- server-side `TrustedPrincipal` boundary for endpoint and retrieval authorization
- classification filtering before retrieval, ranking, and context construction
- group/document grants for need-to-know controls
- grounded RAG answer endpoint
- safe audit logging
- confidential-only audit listing endpoint
- provider/model metadata in audit records
- document provider-policy fields: `contains_phi`, `external_ai_approved`, `requires_local_processing`
- tested provider-policy decision service for external, enterprise, and local providers
- upload/list/detail support for provider-policy metadata
- provider-policy observe/enforce mode for `/ask/rag` answer generation
- rich-demo corpus
- smoke tests and rich-demo evals, including unauthorized high-similarity access checks
- upload-time provider-policy gate for `embedding` before file read/extraction/chunking/embedding/storage
- upload provider-policy success/block audit metadata
- upload provider-policy enforcement regression test
- architecture/security documentation package

Not done yet:

- React UI
- production authentication/JWT/OIDC
- full production ReBAC/Zanzibar-style authorization
- OCR/scanned PDF support
- provider routing and local/private model implementation
- PHI-ready local/private model path
- observability/tracing
- async/background ingestion

## Priority order

### 1. Provider-policy tests and demo polish

The latest provider-policy work now gates both upload-time embedding and RAG answer generation. Keep docs, demos, and tests aligned with that reality.

Goal:

> Make the distinction obvious: authorization decides who can retrieve content; provider policy decides where authorized content may be processed.

### 2. Documentation polish

Reader-facing docs should stay compact:

```text
docs/ARCHITECTURE.md
docs/SECURITY.md
docs/DEMO.md
docs/ROADMAP.md
docs/TROUBLESHOOTING.md
```

The purpose is not to document every thought. The purpose is to make the project easy to understand, demo, and discuss in interviews.

### 3. ReBAC / document grant hardening

Current grants work, but production-hardening should add:

- direct-user grant tests
- mixed user/group grant tests
- denied edge cases
- same classification but wrong group cases
- explicit grant-change audit events
- stricter behavior for non-public documents with no grants
- separation of confidential clearance from admin/break-glass roles

Goal:

> classification answers “can this user ever see this sensitivity?” while grants answer “does this user need this specific document?”

### 4. Reranker abstraction

Current heuristic reranking is useful and transparent.

Next step:

```text
Reranker interface
  -> heuristic reranker
  -> optional local/API reranker later
```

Rules:

- rerank authorized candidates only
- do not send sensitive/PHI chunks to external rerankers unless provider policy allows it
- keep eval tests stable before changing ranking behavior

### 5. Retrieval eval expansion

Current evals cover allowed paths, denied paths, multi-document comparisons, and unauthorized high-similarity access checks. Continue adding cases for:

- same question across different users
- same source across different classifications
- ambiguous plan names
- broad summary questions
- multi-document comparisons
- lower-clearance fallback behavior
- confidential/admin-only material

Eval strategy:

- assert expected source filenames
- assert key fragments such as dollar amounts or risk labels
- do not assert exact model wording

### 6. React demo UI

A UI would improve presentation value.

Suggested first UI:

- user selector
- document list
- upload form
- ask/RAG panel
- answer with sources
- audit event viewer for confidential/admin user

Keep it simple. The backend/security story is the differentiator.

### 7. Provider / PHI policy boundary

Status: provider-policy foundation, observe mode, and enforce mode are implemented for the two current external model-call paths: upload-time embedding and RAG answer generation.

Done:

- document/provider policy fields:
  - `contains_phi`
  - `external_ai_approved`
  - `requires_local_processing`
- provider modes:
  - `external`
  - `enterprise`
  - `local`
- operation types:
  - `embedding`
  - `answer_generation`
  - `reranking`
- tested provider-policy decision service
- upload provider-policy metadata
- list/detail provider-policy metadata
- upload audit metadata for provider-policy fields
- `/ask/rag` provider-policy audit/enforcement for answer generation
- upload-time embedding provider-policy audit/enforcement before content processing

Current behavior:

```text
upload-time embedding
  -> provider policy evaluated from declared metadata
  -> observe mode audits and continues
  -> enforce mode blocks before file read/extraction/chunking/embedding/storage

RAG answer generation
  -> authorized retrieval
  -> provider policy evaluated for source documents
  -> observe mode audits and answers
  -> enforce mode returns safe fallback without calling answer model
```

Next:

- route-level tests proving answer model is not called when `/ask/rag` enforce blocks
- observe-mode upload test proving blocked policy is audited while upload proceeds
- allowed-upload test proving normal documents still embed in enforce mode
- reranker provider policy
- local/private model route
- retrieval-only mode
- redaction/de-identification pipeline

Core idea:

> Access control decides who can retrieve content. Provider policy decides where that content can be processed.

### 8. Token-based chunking

Current paragraph/sentence-aware character chunking is acceptable for the prototype.

Future improvement:

- tokenizer-based chunks
- 512 to 1,024 token target size
- 10% to 20% overlap
- section/page metadata where available
- stronger tests around boundary behavior

Risk:

- changing chunking may shift retrieval/eval outputs
- update evals carefully

### 9. OCR / scanned PDFs

Text-based PDF support is done.

OCR should remain deferred until there is a clear need.

OCR adds:

- layout complexity
- extraction errors
- confidence scoring requirements
- possible PHI handling issues
- more expensive processing

### 10. Observability

Production-minded observability should track:

- request IDs
- retrieval latency
- embedding latency
- answer generation latency
- candidate counts
- final context count
- blocked/denied events
- provider calls
- model/provider decisions

Possible tools:

- OpenTelemetry
- Prometheus
- structured JSON logs

## Known limitations

### Prototype identity

The app currently uses `X-User-Email` for local/demo identity, gated by demo-auth settings, and resolves that identity into a server-side `TrustedPrincipal`.

This is good for testing access behavior and preserving a clean auth seam, but it is not real authentication.

Production needs:

- OIDC/JWT
- trusted identity claims
- trusted group claims mapped into `TrustedPrincipal`
- service-to-service auth
- role separation

### Confidential admin bypass

Confidential users currently behave like demo admins.

Production should separate:

- confidential clearance
- admin role
- break-glass access
- audit reviewer role

### Provider policy does not equal PHI readiness

The project now has provider-policy fields, a tested decision service, upload metadata, upload-time embedding enforcement, and RAG answer-generation enforcement.

Provider routing, redaction/de-identification, and real local/private provider implementations are still future work.

Do not claim PHI readiness until those production controls exist and are validated.

### Text-based PDF only

PDF support means text-extractable PDF support.

It does not mean:

- scanned PDF support
- OCR support
- layout-aware extraction
- table reconstruction

### Not a full authorization platform

The current SQL-native grants are good for a prototype and demo.

They are not yet a full enterprise ReBAC/Zanzibar-style authorization system.

### Limited UI

The project is backend-first.

A React demo UI would improve presentation, but the core value is already in the backend architecture and security model.

## What not to do yet

Avoid:

- adopting a large RAG framework just to appear advanced
- adding GraphRAG before the current retrieval story is polished
- adding Ory Keto/OpenFGA before hardening the SQL-native grant model
- adding OCR before UI/security/doc polish
- claiming PHI readiness before redaction, local/private routing, compliance validation, and production auth exist
- overengineering Kubernetes/Helm before the project is demoable
