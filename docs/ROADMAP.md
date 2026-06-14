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
- rich-demo corpus
- smoke tests and rich-demo evals, including unauthorized high-similarity access checks
- architecture/security documentation package

Not done yet:

- React UI
- production authentication/JWT/OIDC
- full production ReBAC/Zanzibar-style authorization
- OCR/scanned PDF support
- provider policy enforcement/routing
- PHI-ready local/private model path
- observability/tracing
- async/background ingestion

## Priority order

### 1. Documentation polish

Reader-facing docs should stay compact:

```text
docs/ARCHITECTURE.md
docs/SECURITY.md
docs/DEMO.md
docs/ROADMAP.md
docs/TROUBLESHOOTING.md
```

The purpose is not to document every thought. The purpose is to make the project easy to understand, demo, and discuss in interviews.

### 2. ReBAC / document grant hardening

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

### 3. Reranker abstraction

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

### 4. Retrieval eval expansion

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

### 5. React demo UI

A UI would improve presentation value.

Suggested first UI:

- user selector
- document list
- upload form
- ask/RAG panel
- answer with sources
- audit event viewer for confidential/admin user

Keep it simple. The backend/security story is the differentiator.

### 6. Provider / PHI policy boundary

Before positioning the project as PHI-ready, add provider routing and data-egress controls.

Needed concepts:

- document/provider policy fields
- external-AI-allowed flag
- embedding provider decision
- answer provider decision
- reranker provider decision
- local/private model route
- retrieval-only mode
- redaction/de-identification pipeline
- audit events for provider decisions

Core idea:

> Access control decides who can retrieve content. Provider policy decides where that content can be processed.

### 7. Token-based chunking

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

### 8. OCR / scanned PDFs

Text-based PDF support is done.

OCR should remain deferred until there is a clear need.

OCR adds:

- layout complexity
- extraction errors
- confidence scoring requirements
- possible PHI handling issues
- more expensive processing

### 9. Observability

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

### Provider policy not fully enforced yet

The project has the right provider-boundary design, but policy-based routing is still future work.

Until that exists, do not claim PHI readiness.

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
- claiming PHI readiness before provider routing exists
- overengineering Kubernetes/Helm before the project is demoable
