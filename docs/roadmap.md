# Roadmap

## Current checkpoint

The backend is now demo-ready and security-focused.

Completed:

- FastAPI + PostgreSQL/pgvector backend.
- Real embeddings behind service boundary.
- `.txt`, `.docx`, and text-based `.pdf` ingestion.
- Classification metadata.
- Prototype users and clearance levels.
- Group/document grants.
- Authorization-filtered document listing and retrieval.
- Grounded RAG answer endpoint.
- Safe audit logging.
- Audit listing endpoint.
- Retrieval quality improvements: keyword candidates, neighbor expansion, heuristic reranking, safer filename pruning, source dedupe.
- Smoke tests and rich-demo evals.

## Recommended roadmap

### 1. Documentation polish

Highest value now.

Deliverables:

- `README.md`
- `docs/architecture.md`
- `docs/security-model.md`
- `docs/retrieval-pipeline.md`
- `docs/ingestion.md`
- `docs/audit-logging.md`
- `docs/provider-policy-boundary.md`
- `docs/demo-script.md`
- `docs/known-limitations.md`

Why:

- The project already has real substance.
- Docs make it understandable in interviews.
- Security decisions need to be explicit before more code is added.

### 2. ReBAC / document grants hardening

Current model works, but can be deepened.

Useful next items:

- direct user grant test/scenario
- group grant test/scenario
- clearance allowed but grant denied
- grant allowed but clearance denied
- missing grant denial behavior
- review document detail behavior
- review cleanup/delete authorization
- decide whether confidential users should keep grant bypass behavior
- improve audit coverage for grant-denied access attempts

Avoid spending a whole session on low-value tests unless they protect a change.

### 3. Reranker abstraction

Current reranking is useful but heuristic-specific.

Future shape:

```text
Reranker
  -> HeuristicReranker
  -> LocalModelReranker
  -> ExternalModelReranker
```

Why:

- Cleaner architecture.
- Easier future local/model reranker.
- Connects to provider policy: sensitive chunks should not be sent to external rerankers.

### 4. More retrieval evals

Add evals for:

- broad summary questions
- ambiguous source names
- same question across different users
- same source across classifications
- unauthorized high-similarity documents
- comparison questions
- insufficient authorized context

Goal:

```text
improve retrieval without weakening security
```

### 5. React demo UI

Build only after backend/docs are clear.

Start with demo mode, not real auth.

UI should show:

- upload `.txt`, `.docx`, text-based `.pdf`
- select classification
- choose demo user
- ask question
- show answer with citations
- show source cards with classification badges
- show audit event list for confidential user

Do not start with JWT/OIDC. Add real auth later.

### 6. Provider policy / PHI boundary

Major enterprise-security milestone.

Add:

- `app/services/policy.py`
- local/private embedding provider option
- local/private answer generation or retrieval-only mode
- redaction/de-identification before chunking and embedding
- post-retrieval/pre-prompt scrub
- model-call audit events with provider mode and source chunk IDs
- classification-based external provider blocking

This is required before positioning the project as PHI-ready.

### 7. Token-aware chunking

Current chunking is acceptable.

Future:

- 512 to 1,024 token chunks
- 10% to 20% overlap
- paragraph/sentence boundary preservation
- tokenizer-based `token_count`
- section/page metadata when available

Risk:

- May change eval outputs.
- Should be done with tests/evals in place.

### 8. Observability

Add metrics/tracing for:

- request IDs
- retrieval latency
- embedding latency
- answer generation latency
- candidate counts
- final context count
- blocked/denied events
- provider calls

Potential tools later:

- OpenTelemetry
- Prometheus
- structured logs

### 9. Async/background ingestion

Current synchronous upload is fine for demo.

Future production shape:

```text
upload accepted
  -> background extraction/chunk/embed
  -> document status: pending/processing/ready/failed
  -> retry/error details
```

### 10. Advanced retrieval / GraphRAG

Later only.

Use when documents require entity/relationship reasoning.

Do not adopt a heavyweight external RAG framework too early. The value of AccessAware is its clear, security-focused design.

## What not to do yet

Avoid:

- adopting a large RAG framework directly
- rewriting in another stack
- adding GraphRAG too early
- adding Ory Keto/OpenFGA before understanding the SQL-native model
- adding OCR before docs/UI/security polish
- claiming PHI readiness before provider routing exists
- overengineering Kubernetes/Helm before the project is demoable
