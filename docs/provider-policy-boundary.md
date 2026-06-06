# Provider Policy Boundary

## Purpose

Access-aware retrieval controls who can retrieve content.

Provider policy controls where that content is allowed to be processed.

Both are required for a real regulated/PHI-capable system.

## Key idea

A user may be authorized to read sensitive content, but that does not automatically mean the system may send that content to an external AI provider.

Access control question:

```text
Is this user allowed to retrieve this content?
```

Provider policy question:

```text
Is this content allowed to leave this environment for embedding, reranking, or answer generation?
```

## Model-call egress points

AI provider calls can expose data at multiple stages.

| Stage | Data that may leave |
|---|---|
| Document embedding | Document text/chunks. |
| Question embedding | User query/question. |
| External reranking | User question plus candidate chunks. |
| Answer generation | Top retrieved chunks and user question. |

## Default policy direction

| Classification / sensitivity | Default model policy |
|---|---|
| Public | External embeddings and external answer generation may be allowed. |
| Low-risk internal | External provider may be allowed if policy/contracts/logging permit. |
| Restricted | Prefer local/private embeddings; external generation only if approved and logged. |
| Confidential / PHI / highly sensitive | Local/private embedding and generation, or retrieval-only mode. |
| Legal hold / external-AI-disallowed | No external model calls; local-only or retrieval-only. |

## Future policy service

A future implementation could add:

```text
app/services/policy.py
```

Possible decisions:

```python
can_embed_document_externally(document_policy) -> bool
can_embed_question_externally(user, question, source_scope) -> bool
can_send_chunks_to_answer_model(user, chunks, provider) -> bool
can_use_external_reranker(user, chunks, provider) -> bool
```

## Policy metadata

Future document metadata could include:

- `contains_phi`
- `contains_pii`
- `external_ai_allowed`
- `requires_private_model`
- `requires_redaction`
- `retention_policy`
- `legal_hold`
- `sensitivity_label`

## Privacy-by-design ingestion

For PHI-capable workloads, sensitive identifiers should be handled before chunking and embedding.

Possible flow:

```text
extract text
  -> detect PHI/PII/secrets
  -> redact/tokenize identifiers
  -> chunk scrubbed text
  -> embed approved text
  -> store policy metadata
```

Example:

```text
Patient Jane Smith has claim ID 12345.
-> Patient <PATIENT_1> has claim ID <CLAIM_ID_1>.
```

## Post-retrieval scrub

Even after access-aware retrieval, the system may need to scrub retrieved chunks before prompt construction.

Possible flow:

```text
retrieve authorized chunks
  -> evaluate provider policy
  -> scrub if required
  -> block external call if still disallowed
  -> answer with approved provider or return policy-blocked response
```

## Policy-blocked response

If a user is allowed to know the content but the configured model provider is not allowed to process it, the system should return a clear response.

Example:

```text
You are authorized to access matching content, but this document's policy does not allow external AI processing in the current environment. Use an approved private model or retrieval-only workflow.
```

## Local/private provider path

Future provider abstraction should support:

- external provider for low-risk demo content
- private enterprise provider
- local embedding model
- local answer model
- retrieval-only mode

## Why this matters for interviews

This shows mature security judgment.

AccessAware RAG is not claiming:

```text
we filter retrieval, therefore it is PHI-ready
```

It is claiming:

```text
authorization-aware retrieval is necessary, and production PHI use also requires provider-policy controls, redaction, and approved model infrastructure
```
