# Security Model

## Core invariant

The central security invariant is:

> Authorization must happen before vector ranking, keyword matching, neighbor expansion, reranking, prompt construction, and LLM generation.

The model should never receive unauthorized context.

This is the difference between secure RAG and a RAG system that merely asks the LLM to behave.

## Threat model

The project is designed around these risks:

| Risk | Description | Control |
|---|---|---|
| Cross-user data leakage | User asks a question and semantically similar restricted documents are retrieved. | Apply authorization before retrieval/ranking. |
| Prompt injection | Retrieved text tries to override instructions or reveal data. | Retrieve only authorized context; system prompt requires grounded answers. |
| Over-broad clearance | User has clearance but no business need for a document. | Add group/document grants as a need-to-know layer. |
| Sensitive audit logs | Logs accidentally store prompts, answers, chunks, or PHI. | Log safe metadata only. |
| External provider exposure | Authorized sensitive chunks are sent to an external model. | Future provider-policy boundary and private/local model routing. |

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

A user's clearance allows access to that level and lower levels.

Examples:

```text
public user       -> public
internal user     -> public, internal
restricted user   -> public, internal, restricted
confidential user -> public, internal, restricted, confidential
```

## Grant model

Classification alone is not enough.

A restricted user should not automatically see every restricted document. They should only see restricted documents they have a business reason to access.

Grant rule:

```text
User can access a document if:

1. user clearance allows document classification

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

Current rule:

```text
no grants = open within classification
grants exist = restricted audience within classification
```

This keeps simple demo documents usable without requiring every document to have grants.

For stricter production environments, this could become:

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

In production, a confidential user should not necessarily bypass need-to-know grants.

## Authorization-before-retrieval

Correct secure order:

```text
resolve user
  -> derive allowed classifications
  -> derive group memberships
  -> filter authorized documents/chunks
  -> perform vector ranking
  -> add authorized keyword candidates
  -> expand neighbors inside authorized documents
  -> rerank authorized chunks
  -> build context
  -> send context to model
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

## Audit safety

Audit logs should prove enforcement without becoming another sensitive-data store.

Good audit details:

- filter applied
- allowed classifications
- group IDs used
- source document IDs
- source classifications
- top chunk IDs
- provider/model names
- retrieval limits
- denied reason

Avoid logging:

- full questions when policy treats them as sensitive
- generated answers
- chunk text
- full document content
- embeddings
- PHI/PII/secrets

## AI provider boundary

Access control answers this question:

> Who is allowed to retrieve this content?

It does not fully answer:

> Where is this content allowed to be processed?

For real regulated/PHI-capable use, the system needs provider policy controls.

Examples:

| Sensitivity | Default policy direction |
|---|---|
| public | External embedding/answer generation may be allowed. |
| low-risk internal | External provider may be allowed if policy/contracts/logging permit. |
| restricted | Prefer local/private embeddings; external generation only if approved and logged. |
| confidential / PHI / highly sensitive | Local/private model or retrieval-only mode. |
| legal hold / external-AI-disallowed | No external model calls. |

## Known security limitations

- `X-User-Email` is prototype identity only.
- No JWT/OIDC integration yet.
- Confidential users currently bypass grant filtering as demo admins.
- Provider-policy routing is not yet implemented.
- External model calls are acceptable only for synthetic/demo or policy-approved data.
- The project should not be marketed as PHI-ready until provider routing, redaction, and approved private/local processing are implemented.

## Interview explanation

> I treated RAG security as a backend authorization problem, not just a prompt problem. The system resolves the user, applies classification and document-grant filters before vector search and reranking, and only then builds LLM context from authorized chunks. Audit logs record safe enforcement metadata without storing prompts, answers, or document text.
