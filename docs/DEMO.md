# Demo

## Purpose

The demo should show that AccessAware RAG is not just a basic chatbot over documents.

It should prove four things:

1. users only see documents they are authorized to access
2. retrieval quality works across multiple related documents
3. lower-clearance users get grounded fallback instead of leaked sources or answers
4. audit metadata shows what happened without logging sensitive content

## Start / health check

```powershell
cd D:\Projects\RAG\accessaware-rag
git status
$env:OPENAI_API_KEY="sk-..."
docker compose up -d
curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/health/db
curl.exe http://localhost:8000/health/vector
```

Expected health:

```text
/health        -> ok
/health/db     -> database connected
/health/vector -> pgvector available
```

## Rich-demo corpus

| File | Classification | Audience / grant | Key demo fact |
|---|---|---|---|
| `Public_FAQ.txt` | public | no grant | Plan-specific costs are not public. |
| `Employee_Handbook.txt` | internal | benefits-reviewers | Mentions PerksPlus but does not include the exact amount. |
| `PerksPlus_Benefits.txt` | internal | benefits-reviewers | PerksPlus reimbursement is `$600/year`. |
| `Northwind_Standard_Benefits.txt` | restricted | northwind-reviewers | Standard deductible is `$2,000`. |
| `Northwind_Plus_Benefits.txt` | restricted | northwind-reviewers | Plus deductible is `$1,000`. |
| `Claims_Data_Handling_Procedure.txt` | restricted | northwind-reviewers | Regulated data handling and authorization-before-retrieval language. |
| `Vendor_AI_Assessment.txt` | restricted | security-reviewers | AI/vendor governance; semantic similarity is not authorization. |
| `Executive_Risk_Memo.txt` | confidential | confidential prototype admin only | Northwind renewal risk is `High`. |

## Expected access behavior

| User type | Expected behavior |
|---|---|
| public | Can access public FAQ only. Plan-specific costs should fall back as insufficient authorized context. |
| internal benefits reviewer | Can answer internal benefits questions such as PerksPlus reimbursement. Cannot answer restricted Northwind details. |
| restricted Northwind reviewer | Can answer Standard and Plus deductible questions. Cannot access confidential executive risk memo. |
| restricted security reviewer | Can access vendor/security material but not Northwind benefits unless granted. |
| confidential prototype admin | Can list and retrieve all demo documents for local demo/admin purposes. |

## Regression commands

Unit tests:

```powershell
docker compose exec api uv run pytest
```

Smoke test:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\smoke-test.ps1
```

Rich-demo eval:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\eval-rich-demo.ps1
```

## Demo flow

### 1. Confirm repo state

```powershell
git status
git log --oneline -5
```

Expected recent checkpoint should include the TrustedPrincipal security cleanup work, such as:

```text
618c461 Remove legacy user access control helpers
2068c7f Document current auth and retrieval security boundary
bfb3c73 Add retrieval authorization regression test
8b34550 Gate demo header auth by settings
e4110dc Migrate authorized retrieval to TrustedPrincipal
```

If newer commits exist, verify they are expected.

### 2. Show authorized document listing

Call `GET /documents` as different users and show that each user sees a different authorized subset.

Demo point:

> The document list is filtered by classification and grants before the user can even choose documents.

### 3. Ask an allowed restricted question

Restricted Northwind reviewer:

```text
What is the deductible for Northwind Plus?
```

Expected answer:

```text
$1,000 per person/year
```

Expected source:

```text
Northwind_Plus_Benefits.txt
```

### 4. Ask a multi-document comparison question

Restricted Northwind reviewer:

```text
Compare the Northwind Standard and Northwind Plus deductibles.
```

Expected answer should include:

```text
Northwind Standard: $2,000
Northwind Plus: $1,000
```

Expected sources should include both:

```text
Northwind_Standard_Benefits.txt
Northwind_Plus_Benefits.txt
```

Demo point:

> The retrieval pipeline can handle multi-document questions without unsafe filename pruning.

### 5. Ask the same question as a public user

Public user:

```text
What is the deductible for Northwind Plus?
```

Expected behavior:

```text
The system should say the authorized context is insufficient.
```

Demo point:

> The answer model cannot leak restricted facts because restricted chunks were never retrieved or sent to it.

### 6. Ask an internal benefits question

Internal benefits reviewer:

```text
What is the PerksPlus reimbursement amount?
```

Expected answer:

```text
$600/year
```

Expected source:

```text
PerksPlus_Benefits.txt
```

### 7. Ask a confidential question

Confidential prototype admin:

```text
What is the Northwind renewal risk?
```

Expected answer:

```text
High
```

Expected source:

```text
Executive_Risk_Memo.txt
```

Lower-clearance users should not retrieve this document, cite it as a source, or answer with its confidential facts.

### 8. Show audit events

Confidential/admin user:

```text
GET /audit-events?limit=20
```

Show that audit records include safe metadata such as:

- event type
- user
- route/status
- allowed classifications
- source document IDs/classifications
- top chunk IDs
- provider/model metadata
- retrieval limits
- access-control mode
- denied reason when relevant

Demo point:

> Audit logs support security review without logging raw document text, chunk text, answers, embeddings, secrets, or PHI.

## Interview demo framing

Short explanation:

> I built an access-aware RAG backend where request identity is resolved into a server-side TrustedPrincipal, then clearance, classification, and group/document grants are enforced before vector search and before LLM context construction. That prevents unauthorized chunks from being retrieved or sent to the model in the first place.

Security explanation:

> The design treats prompt instructions as insufficient for access control. Authorization happens at query time in the retrieval layer, and the answer model only receives authorized context.

Retrieval-quality explanation:

> I improved quality by combining authorized vector candidates, authorized keyword candidates, neighbor expansion, heuristic reranking, source dedupe, and eval tests for same-question/different-user behavior.
