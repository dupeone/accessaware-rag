# Troubleshooting

## Start project

```powershell
cd D:\Projects\RAG\accessaware-rag
git status
$env:OPENAI_API_KEY="<your_openai_api_key>"
docker compose up -d
curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/health/db
curl.exe http://localhost:8000/health/vector
```

## Regression checks

Unit tests:

```powershell
docker compose exec api uv run pytest
```

Focused upload provider-policy test:

```powershell
docker compose exec api uv run pytest tests/test_upload_provider_policy.py
```

Smoke tests:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\smoke-test.ps1
```

Rich-demo evals:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\eval-rich-demo.ps1
```

## Safe shutdown

```powershell
git status
docker compose stop
```

Full compose shutdown while keeping volumes/data:

```powershell
docker compose down
```

Do not use unless intentionally deleting the database volume:

```powershell
docker compose down -v
```

## Demo auth configuration

Local demo identity uses `X-User-Email`, but the header should only be accepted when demo auth is explicitly enabled.

Expected local/demo settings:

```text
AUTH_MODE=demo
DEMO_AUTH_ENABLED=true
```

If demo header auth appears to work outside demo mode, stop and inspect auth configuration before continuing.

## Common issues

| Symptom | Likely cause | Fix |
|---|---|---|
| `OPENAI_API_KEY` warning | Environment variable missing in current PowerShell session. | Set `$env:OPENAI_API_KEY` again; recreate API container if needed. |
| Weird `curl` output | PowerShell alias instead of real curl binary. | Use `curl.exe`. |
| JSON body malformed | Bash-style quoting in PowerShell or inline `curl.exe` JSON. | Use `Invoke-RestMethod` with `ConvertTo-Json`, or write JSON to a temp file and pass `--data-binary "@file.json"`. |
| Multipart `source` ignored | Sent as query param instead of form field. | Use `-F "source=..."`. |
| Multipart `classification_level` ignored | Sent as query param instead of form field. | Use `-F "classification_level=..."`. |
| Provider-policy blocked upload returns 403 | `PROVIDER_POLICY_MODE=enforce`, `AI_PROVIDER_MODE=external`, and metadata such as `classification_level=confidential`, `contains_phi=true`, `external_ai_approved=false`, or `requires_local_processing=true`. | This is expected. Use observe mode for audit-only rollout, local provider mode for local-only testing, or upload content approved for the configured provider. |
| Script blocked | PowerShell execution policy. | Use `powershell -ExecutionPolicy Bypass -File ...`. |
| API container cannot see file | Windows path vs container path. | Use `/tmp` in container or `docker compose cp`. |
| Eval wording changes | LLM nondeterminism. | Assert expected filenames/key fragments, not exact prose. |
| `ModuleNotFoundError: No module named 'app'` | Script run directly instead of as module or without project path. | Use `docker compose exec api uv run python -m scripts.<script_name>` or set `PYTHONPATH=/app`. |
| README/doc update too large | Replaced file wholesale instead of surgical edit. | Restore file and update sections carefully. |
| Demo identity unexpectedly denied | Demo auth settings are missing or disabled. | Confirm `AUTH_MODE=demo` and `DEMO_AUTH_ENABLED=true` for local demo runs. |

## PowerShell curl JSON-file pattern

This avoids PowerShell mangling inline JSON quotes.

```powershell
@'
{"question":"What is the Northwind renewal risk rating in the Executive Risk Memo?","source":"rich-demo"}
'@ | Set-Content -NoNewline .\rag_body.json

curl.exe -X POST "http://localhost:8000/ask/rag" `
  -H "Content-Type: application/json" `
  -H "X-User-Email: confidential.user@example.com" `
  --data-binary "@rag_body.json"

Remove-Item .\rag_body.json
```

## PowerShell JSON pattern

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

## Multipart upload pattern

```powershell
curl.exe -X POST "http://localhost:8000/documents/upload" `
  -H "X-User-Email: confidential.user@example.com" `
  -F "file=@sample.docx" `
  -F "source=upload" `
  -F "classification_level=internal" `
  -F "contains_phi=false" `
  -F "external_ai_approved=true" `
  -F "requires_local_processing=false"
```

## Git diff patterns

Review one file:

```powershell
git --no-pager diff --unified=80 -- docs\SECURITY.md
```

Review docs only:

```powershell
git --no-pager diff --unified=80 -- docs
```

Stage compact docs:

```powershell
git add README.md docs\ARCHITECTURE.md docs\SECURITY.md docs\DEMO.md docs\ROADMAP.md docs\TROUBLESHOOTING.md
```

Commit:

```powershell
git commit -m "Update docs for provider policy enforcement"
```

## Replacement checklist

When replacing the old docs package:

1. Keep the fixed `README.md` from yesterday.
2. Replace the old many-file `docs/` package with the compact set.
3. Delete old reader-facing fragments that were merged:
   - `audit-logging.md`
   - `ingestion.md`
   - `provider-policy-boundary.md`
   - `retrieval-pipeline.md`
   - `security-model.md`
   - `demo-script.md`
   - `known-limitations.md`
   - `roadmap.md`
   - `copy-into-repo.md`
4. Decide whether to keep `interview-notes.md` privately outside the public docs.
5. Run at least `git diff` and `pytest`; run smoke/eval if you want checkpoint confidence.
