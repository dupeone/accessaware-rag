# Security

## Core invariant

The central security invariant is:

> Authorization must happen before vector ranking, keyword matching, neighbor expansion, reranking, prompt construction, and LLM generation.

The model should never receive unauthorized context.

This is the difference between secure RAG and a RAG system that merely asks the model to behave.

## Current auth and retrieval security boundary

AccessAware RAG currently uses a server-side `TrustedPrincipal` as the authorization boundary for endpoints and retrieval.

Current demo identity flow:

```text
X-User-Email
  -> get_current_user()
  -> get_current_principal()
  -> resolve_principal_from_user()
  -> TrustedPrincipal
  -> endpoint and retrieval authorization
```

Important security properties:

- Endpoint authorization should depend on `TrustedPrincipal`, not directly on raw `X-User-Email`.
- Demo header authentication is accepted only when `AUTH_MODE=demo` and `DEMO_AUTH_ENABLED=true`.
- Non-demo auth modes must not silently fall back to demo header authentication.
- Document listing, document detail, cleanup, upload/delete controls, audit access, vector ask, and RAG ask use `TrustedPrincipal`.
- Document detail access enforces both classification and grants, preventing direct-ID access to grant-protected documents.
- Authorized retrieval applies classification and grant filters before vector ranking, keyword candidate selection, reranking, prompt construction, and model context construction.
- The model should never receive unauthorized chunks.

Current proof points:

- Unit tests cover principal construction, clearance ordering, access-control helpers, demo auth guard behavior, and retrieval authorization ordering.
- Smoke tests verify document visibility and RAG behavior across public, internal, restricted, and confidential users.
- Rich-demo evals verify allowed paths, denied paths, and unauthorized high-similarity questions for benefits, Northwind, and executive-risk documents.

## Threat model

| Risk | Description | Control |
|---|---|---|
| Cross-user data leakage | A user asks a question and semantically similar restricted documents are retrieved. | Apply authorization before retrieval and ranking. |
| Prompt injection | Retrieved text tries to override instructions or reveal data. | Retrieve only authorized context; require grounded answers. |
| Over-broad clearance | A user has clearance but no business need for a document. | Add group/document grants as a need-to-know layer. |
| Sensitive audit logs | Logs accidentally store prompts, answers, chunks, PHI, or secrets. | Log safe metadata only. |
| External provider exposure | Authorized sensitive chunks are sent to an external model. | Add provider-policy routing and private/local model options. |

## Access model

Access is based on:

- user identity
- user clearance level
- document classification
- user group membership
- document-level grants

Classification ladder:

```text
public -> internal -> restricted -> confidential
```

A user's clearance allows access to that level and lower levels:

```text
public user       -> public
internal user     -> public, internal
restricted user   -> public, internal, restricted
confidential user -> public, internal, restricted, confidential
```

## Grant model

Classification alone is not enough.

A restricted user should not automatically see every restricted document. They should only see restricted documents they have a business reason to access.

Current grant rule:

```text
User can access a document if:

1. user clearance allows the document classification

AND

2. either:
   - the document has no grants
   - the document is directly granted to the user
   - the document is granted to one of the user's groups
   - the user is a confidential prototype admin
```

Important design decision:

> Grants do not bypass classification.

A grant is not a magic allow. If an internal user is granted to a confidential document, classification should still deny access.

## No-grant behavior

Current prototype rule:

```text
no grants = open within classification
grants exist = restricted audience within classification
```

This keeps simple demo documents usable without requiring every document to have grants.

For stricter production environments, the rule can become:

```text
every non-public document requires an explicit grant
```

## Confidential prototype admin behavior

Current prototype behavior:

```text
confidential clearance = view-all demo admin
```

This is useful for local demos and smoke tests.

Production should separate:

- clearance level
- admin role
- break-glass access
- audit reviewer role

In production, a confidential user should not automatically bypass need-to-know grants.

## Safe retrieval order

Correct order:

```text
resolve demo/local identity when enabled
  -> build TrustedPrincipal
  -> derive allowed classifications from TrustedPrincipal
  -> use TrustedPrincipal group memberships
  -> filter authorized documents/chunks
  -> perform vector ranking over authorized candidates only
  -> add authorized keyword candidates only
  -> expand neighbors inside authorized documents
  -> rerank authorized chunks
  -> build context from authorized chunks only
  -> send authorized context to model
  -> audit safe metadata
```

Unsafe order:

```text
retrieve top vector matches from all documents
  -> send to model
  -> ask model not to reveal unauthorized content
```

The unsafe order gives the model access to data the user should not see.

## Neighbor expansion safety

Neighbor expansion improves answer quality by adding adjacent chunks from the same document.

Security rule:

```text
seed chunk must be authorized
neighbor chunks must belong to the same authorized document
```

Neighbor expansion must not jump into unauthorized documents.

## Reranking safety

Reranking should operate only on authorized candidates.

Current model:

```text
authorized vector candidates
+ authorized keyword candidates
+ authorized neighboring chunks
-> heuristic reranking
```

Future model-based rerankers must follow provider policy. Sensitive or PHI-containing chunks should not be sent to an external reranking service unless explicitly allowed.

## Audit logging

Audit logging proves that the system enforced authorization and operated safely.

The goal is not to store everything. The goal is to record enough metadata to understand what happened without turning logs into a sensitive data store.

Useful audit metadata:

| Metadata | Why it helps |
|---|---|
| `event_type` | Classifies the action. |
| `user_email` / `user_id` | Ties event to user. |
| `route` | Shows which endpoint was used. |
| `status` | Success, denied, or error. |
| `result_count` | Shows retrieval/listing size. |
| `source_filter` | Shows requested corpus/source. |
| `allowed_classifications` | Shows classification scope. |
| `source_document_ids` | Shows contributing docs without logging content. |
| `source_classifications` | Confirms classification boundaries. |
| `top_chunk_ids` | Supports debugging without chunk text. |
| `provider` / `embedding_model` / `answer_model` | Tracks model/provider usage. |
| `retrieval_limit` | Shows context-size control. |
| `access_control` | Confirms classification/grants mode. |
| `grant_filter_mode` | Shows enforced vs prototype bypass behavior. |
| `denied_reason` | Supports security review. |

Avoid logging:

- full questions when sensitive policy says not to
- generated answers
- retrieved chunk text
- full document text
- embeddings
- PHI/PII
- secrets
- confidential raw details

Implemented audit event categories include:

- document upload succeeded
- vector question asked
- RAG question asked
- cleanup blocked/succeeded
- access denied
- audit events access denied
- audit events listed / retrieved

Potential future event categories:

- document listed
- document detail accessed
- grant changed
- provider policy blocked
- redaction applied
- model-call policy decision

## Audit listing endpoint

The audit listing endpoint is confidential/admin-only in the prototype.

Example usage:

```text
GET /audit-events?limit=20
GET /audit-events?event_type=RAG_QUESTION_ASKED&limit=10
```

Rules:

- require `X-User-Email`
- allow confidential/admin user only
- return newest events first
- support safe filters such as `limit` and `event_type`
- do not expose anything more sensitive than the audit rows already contain

## Provider / PHI boundary

Access control answers:

> Who is allowed to retrieve this content?

It does not fully answer:

> Where is this content allowed to be processed?

For real regulated or PHI-capable use, provider calls should be treated as data egress events.

| Sensitivity | Default policy direction |
|---|---|
| public | External embedding and answer generation may be allowed. |
| low-risk internal | External provider may be allowed if contracts, logging, and policy permit. |
| restricted | Prefer local/private embeddings; external generation only if approved and logged. |
| confidential / PHI / highly sensitive | Local/private embedding and generation, or retrieval-only mode. |
| legal hold / external-AI-disallowed | No external model calls; local-only or retrieval-only. |

Future provider-policy controls should include:

- document sensitivity labels beyond classification
- external-AI-allowed flag
- embedding provider policy
- answer provider policy
- reranker provider policy
- local/private model routing
- retrieval-only mode
- redaction/de-identification before model calls
- audit metadata for provider decisions

## Security limitations

Current limitations to avoid overclaiming:

- prototype identity via gated `X-User-Email` demo auth, not real JWT/OIDC auth
- confidential user behaves as demo admin
- no full production-grade ReBAC/Zanzibar model yet
- provider routing is designed but not fully implemented
- not PHI-ready until provider policy, redaction, and local/private model paths exist
- audit safety depends on discipline when adding new event details
