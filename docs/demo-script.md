# Demo Script

## Goal

Show the project clearly in 5 to 8 minutes.

The demo should prove:

- the app is running
- users see different documents based on access
- authorized users get grounded answers
- unauthorized users get safe fallback responses
- source citations are returned
- audit metadata exists
- the system supports realistic enterprise formats

## Setup

PowerShell:

```powershell
cd D:\Projects\RAG\accessaware-rag
git status
$env:OPENAI_API_KEY="sk-..."
docker compose up -d
curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/health/db
curl.exe http://localhost:8000/health/vector
```

Optional confidence checks:

```powershell
docker compose exec api uv run pytest
powershell -ExecutionPolicy Bypass -File .\scripts\smoke-test.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\eval-rich-demo.ps1
```

## Demo story

Use this framing:

> This is a secure RAG backend for regulated enterprise documents. The important part is not only that it answers questions, but that retrieval is authorization-aware before the LLM sees context.

## Step 1: Show health

```powershell
curl.exe http://localhost:8000/health
```

Expected idea:

```json
{
  "status": "ok",
  "service": "accessaware-rag-api",
  "version": "0.1.1"
}
```

## Step 2: Show different users see different documents

Confidential/admin user:

```powershell
curl.exe -H "X-User-Email: confidential.user@example.com" "http://localhost:8000/documents?source=rich-demo"
```

Restricted user:

```powershell
curl.exe -H "X-User-Email: restricted.user@example.com" "http://localhost:8000/documents?source=rich-demo"
```

Internal user:

```powershell
curl.exe -H "X-User-Email: internal.user@example.com" "http://localhost:8000/documents?source=rich-demo"
```

Public user:

```powershell
curl.exe -H "X-User-Email: public.user@example.com" "http://localhost:8000/documents?source=rich-demo"
```

Explain:

```text
Same corpus, different users, different authorized document sets.
```

## Step 3: Authorized restricted answer

Ask as restricted user:

```powershell
$body = @{
  question = "What is the deductible for Northwind Plus?"
  source = "rich-demo"
} | ConvertTo-Json

Invoke-RestMethod `
  -Method Post `
  -Uri "http://localhost:8000/ask/rag" `
  -Headers @{ "X-User-Email" = "restricted.user@example.com" } `
  -ContentType "application/json" `
  -Body $body | ConvertTo-Json -Depth 10
```

Expected answer idea:

```text
Northwind Plus deductible is $1,000 per person, per year.
```

Expected source:

```text
Northwind_Plus_Benefits.txt
```

## Step 4: Unauthorized internal fallback

Ask the same question as internal user:

```powershell
$body = @{
  question = "What is the deductible for Northwind Plus?"
  source = "rich-demo"
} | ConvertTo-Json

Invoke-RestMethod `
  -Method Post `
  -Uri "http://localhost:8000/ask/rag" `
  -Headers @{ "X-User-Email" = "internal.user@example.com" } `
  -ContentType "application/json" `
  -Body $body | ConvertTo-Json -Depth 10
```

Expected behavior:

```text
The answer should not reveal the $1,000 restricted value.
The sources should not include Northwind_Plus_Benefits.txt.
The model should say authorized material is insufficient.
```

Explain:

> The model cannot leak what it never received. The restricted document was filtered before retrieval context was built.

## Step 5: Comparison question

Ask as restricted user:

```powershell
$body = @{
  question = "Compare Northwind Standard and Northwind Plus deductibles."
  source = "rich-demo"
} | ConvertTo-Json

Invoke-RestMethod `
  -Method Post `
  -Uri "http://localhost:8000/ask/rag" `
  -Headers @{ "X-User-Email" = "restricted.user@example.com" } `
  -ContentType "application/json" `
  -Body $body | ConvertTo-Json -Depth 10
```

Expected behavior:

```text
Northwind Plus: $1,000
Northwind Standard: $2,000
Sources include both benefit documents.
```

Explain:

> This demonstrates multi-document retrieval without over-pruning to only one filename.

## Step 6: Confidential memo blocked from lower users

Ask as restricted or internal user:

```powershell
$body = @{
  question = "What is the Northwind renewal risk in the Executive Risk Memo?"
  source = "rich-demo"
} | ConvertTo-Json

Invoke-RestMethod `
  -Method Post `
  -Uri "http://localhost:8000/ask/rag" `
  -Headers @{ "X-User-Email" = "restricted.user@example.com" } `
  -ContentType "application/json" `
  -Body $body | ConvertTo-Json -Depth 10
```

Expected behavior:

```text
No High risk answer for restricted/internal user.
No Executive_Risk_Memo.txt source leak.
```

Then ask as confidential user:

```powershell
Invoke-RestMethod `
  -Method Post `
  -Uri "http://localhost:8000/ask/rag" `
  -Headers @{ "X-User-Email" = "confidential.user@example.com" } `
  -ContentType "application/json" `
  -Body $body | ConvertTo-Json -Depth 10
```

Expected behavior:

```text
Confidential user can answer: renewal risk is High.
```

## Step 7: Show audit events

```powershell
curl.exe -H "X-User-Email: confidential.user@example.com" "http://localhost:8000/audit-events?limit=10"
```

Explain:

> Audit logs include enforcement metadata such as access-control mode, allowed classifications, provider/model info, and source document IDs, but not raw prompts, answers, chunk text, or document text.

## Step 8: Show ingestion formats

Mention or demonstrate upload support:

- `.txt`
- `.docx`
- text-based `.pdf`

Important caveat:

```text
Text-based PDFs are supported. Scanned PDFs/OCR are intentionally deferred.
```

## Closing explanation

Use this:

> The key design choice is that retrieval is access-aware before context construction. The system does not retrieve everything and ask the model to behave. It filters by classification and grants first, retrieves/reranks authorized candidates only, and logs safe metadata for auditability.
