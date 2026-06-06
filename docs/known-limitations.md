# Known Limitations

This document should be honest. The project is strong, but it is still a prototype.

## Prototype authentication

Current identity is based on:

```text
X-User-Email
```

This is acceptable for local demo and smoke tests.

Production should use:

- JWT/OIDC
- trusted identity provider claims
- server-side user lookup
- trusted group claims or group sync
- session/token validation

## Confidential user behavior

Current behavior:

```text
confidential user = prototype admin/view-all
```

This is useful for demos.

Production should separate:

- confidential clearance
- admin role
- audit reviewer role
- break-glass access

A confidential user should not automatically bypass all need-to-know grants in a stricter enterprise model.

## External provider boundary

The current demo may use external providers for embeddings and answer generation.

This is acceptable for synthetic/demo documents.

It is not sufficient for real PHI/highly sensitive production use.

Production needs:

- provider policy checks
- local/private model option
- approved enterprise provider controls
- redaction/de-identification where required
- retrieval-only mode for external-AI-disallowed content

## PDF scope

Supported:

```text
text-based PDFs
```

Not supported yet:

```text
scanned PDFs
image-only PDFs
OCR-heavy workflows
layout-heavy extraction
tables requiring structure preservation
```

OCR is deferred intentionally.

## Chunking

Current chunking is character-based with paragraph/sentence preference.

It is good enough for the current milestone.

Future work:

- token-aware chunks
- tokenizer-based token counts
- section/page metadata
- richer chunk provenance

## Keyword retrieval

Current keyword candidates are prototype-scale.

Future replacement options:

- Postgres full-text search
- BM25-style search
- `pg_trgm`
- hybrid retrieval scoring

## Reranking

Current reranking is heuristic/local.

Future:

- formal reranker interface
- local model reranker
- policy-aware external reranker support for low-risk content only

## UI

No React UI yet.

The backend is demoable through PowerShell/curl scripts.

Future UI should start with demo user selection through `X-User-Email`, then add real auth later.

## Admin/grant management

Current grants are seeded/managed through backend data/scripts.

Future admin-lite features:

- list users
- list groups
- list document grants
- add/remove grants
- audit grant changes

Write/admin endpoints should come after read views are stable.

## Production hardening not yet done

Not yet included:

- rate limiting
- full input validation/security review
- authorization on destructive admin actions beyond prototype needs
- secret management beyond local env usage
- deployment hardening
- observability/tracing
- async ingestion
- backups/retention policy
- real tenant isolation

## Positioning limitation

Do not claim:

```text
production-ready PHI RAG system
```

Safer claim:

```text
secure RAG prototype demonstrating authorization-before-retrieval, document classification, group/document grants, grounded citations, and safe audit logging for regulated-document scenarios
```
