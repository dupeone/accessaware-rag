# Troubleshooting

## Start project

```powershell
cd D:\Projects\RAG\accessaware-rag
git status
$env:OPENAI_API_KEY="sk-..."
docker compose up -d
curl.exe http://localhost:8000/health
curl.exe http://localhost:8000/health/db
curl.exe http://localhost:8000/health/vector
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

## Common issues

| Symptom | Likely cause | Fix |
|---|---|---|
| `OPENAI_API_KEY` warning | Env var missing in current PowerShell session. | Set `$env:OPENAI_API_KEY` again and recreate API container if needed. |
| Weird `curl` output | PowerShell alias instead of real curl. | Use `curl.exe`. |
| JSON body malformed | Bash-style quoting in PowerShell. | Build a hashtable and pipe to `ConvertTo-Json`. |
| Multipart `source` ignored | Sent as query param instead of form field. | Use `-F "source=..."`. |
| Script blocked | PowerShell execution policy. | Use `powershell -ExecutionPolicy Bypass -File ...`. |
| API container cannot see file | Windows path vs container path. | Use `/tmp` in container or `docker compose cp`. |
| Eval answer wording changes | LLM nondeterminism. | Assert expected source filenames/key fragments, not exact prose. |
| `ModuleNotFoundError: No module named 'app'` | Script run directly instead of as module. | Use `docker compose exec api uv run python -m scripts.<script_name>`. |

## Test commands

Unit tests:

```powershell
docker compose exec api uv run pytest
```

Smoke tests:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\smoke-test.ps1
```

Rich-demo evals:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\eval-rich-demo.ps1
```

## Git diff on Windows

When reviewing a specific file:

```powershell
git --no-pager diff --unified=80 -- path\to\file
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
  -F "classification_level=internal"
```
