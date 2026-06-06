# Audit Logging

## Purpose

Audit logging proves that the system enforced authorization and operated safely.

The goal is not to store everything.

The goal is to record enough metadata to understand what happened without turning logs into a sensitive data store.

## Current audit philosophy

Safe audit logs should answer:

- who made the request?
- which endpoint was used?
- was access allowed or denied?
- what access-control mode was applied?
- which classifications were allowed?
- which source document IDs/classifications were used?
- which provider/model was used?
- what retrieval limits were used?

Safe audit logs should not contain:

- full prompts/questions when policy treats them as sensitive
- generated answers
- chunk text
- full document content
- embeddings
- raw PHI/PII/secrets

## Useful audit metadata

| Metadata | Why it helps |
|---|---|
| `event_type` | Classifies the action. |
| `user_email` / `user_id` | Ties event to user. |
| `route` | Shows which endpoint was used. |
| `status` | Success/denied/error. |
| `result_count` | Shows retrieval/listing size. |
| `source_filter` | Shows requested corpus/source. |
| `allowed_classifications` | Shows classification scope. |
| `source_document_ids` | Shows which docs contributed without logging content. |
| `source_classifications` | Confirms classification boundaries. |
| `top_chunk_ids` | Supports debugging without chunk text. |
| `provider` / `embedding_model` / `answer_model` | Tracks model/provider usage. |
| `retrieval_limit` | Shows context-size control. |
| `access_control` | Confirms classification/grants mode. |
| `grant_filter_mode` | Shows enforced vs prototype bypass behavior. |
| `denied_reason` | Supports security review. |

## Example audit detail string

```text
access_control=classification_and_grants;
classification_filter_applied=true;
grant_filter_applied=true;
grant_filter_mode=enforced;
allowed_classifications=public,internal,restricted;
user_group_ids=2
```

For the prototype confidential admin:

```text
grant_filter_mode=confidential_bypass
```

## Event types

Current or expected event categories include:

- document upload succeeded/failed
- document listed
- document detail accessed
- vector question asked
- RAG question asked
- cleanup blocked/succeeded
- access denied
- audit events access denied
- audit events listed

## Audit listing endpoint

The audit listing endpoint should remain confidential/admin-only in the prototype.

Recommended behavior:

```text
GET /audit-events?limit=20
GET /audit-events?event_type=RAG_QUESTION_ASKED&limit=10
```

Rules:

- require `X-User-Email`
- allow confidential/admin user only
- return newest events first
- support safe filters like `limit` and `event_type`
- do not expose more sensitive data than audit rows already contain

## Why audit logs are security controls

Audit logs support:

- security regression investigation
- demonstration of authorization enforcement
- model/provider governance
- debugging without content leakage
- future compliance evidence

## Important limitation

Audit logs are only as safe as the details written to them.

When adding new audit events, review every field and ask:

```text
Could this contain document text, user prompts, answers, PHI, secrets, or sensitive source content?
```

If yes, do not log it directly.

Use IDs, counts, classifications, and policy labels instead.
