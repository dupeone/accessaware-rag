$ErrorActionPreference = "Stop"

$BaseUrl = "http://localhost:8000"

function Pass($message) {
    Write-Host "PASS $message" -ForegroundColor Green
}

function Fail($message) {
    Write-Host "FAIL $message" -ForegroundColor Red
    exit 1
}

function Invoke-JsonPost($uri, $headers, $bodyObject) {
    $body = $bodyObject | ConvertTo-Json

    return Invoke-RestMethod `
        -Method Post `
        -Uri $uri `
        -Headers $headers `
        -ContentType "application/json" `
        -Body $body
}

Write-Host "Running AccessAware RAG smoke tests..."

# 1. Health check
try {
    $health = Invoke-RestMethod -Method Get -Uri "$BaseUrl/health"
    Pass "API health endpoint responded"
}
catch {
    Fail "API health endpoint failed: $($_.Exception.Message)"
}

# 2. Confidential user can list clean demo corpus
try {
    $docs = Invoke-RestMethod `
        -Method Get `
        -Uri "$BaseUrl/documents?source=demo" `
        -Headers @{ "X-User-Email" = "confidential.user@example.com" }

    if ($docs.count -ne 6) {
        Fail "Expected 6 demo docs, got $($docs.count)"
    }

    Pass "confidential user sees 6 demo docs"
}
catch {
    Fail "document listing failed: $($_.Exception.Message)"
}

# 3. Internal user can answer PerksPlus from demo corpus
try {
    $result = Invoke-JsonPost `
        -uri "$BaseUrl/ask/rag" `
        -headers @{ "X-User-Email" = "internal.user@example.com" } `
        -bodyObject @{
            question = "What expenses are covered by PerksPlus?"
            source = "demo"
        }

    $sourceDocs = @($result.sources | ForEach-Object { $_.document_id } | Select-Object -Unique)

    if ($sourceDocs -notcontains 16) {
        Fail "Expected PerksPlus demo document 16 in sources"
    }

    if ($result.answer -notmatch "Gym|fitness|PerksPlus") {
        Fail "PerksPlus answer did not contain expected terms"
    }

    Pass "internal user can answer PerksPlus from demo source"
}
catch {
    Fail "internal PerksPlus RAG failed: $($_.Exception.Message)"
}

# 4. Restricted user can answer Northwind Standard deductible
try {
    $result = Invoke-JsonPost `
        -uri "$BaseUrl/ask/rag" `
        -headers @{ "X-User-Email" = "restricted.user@example.com" } `
        -bodyObject @{
            question = "What is the deductible for Northwind Standard?"
            source = "demo"
        }

    $sourceDocs = @($result.sources | ForEach-Object { $_.document_id } | Select-Object -Unique)

    if ($sourceDocs -notcontains 15) {
        Fail "Expected Northwind Standard document 15 in sources"
    }

    if ($result.answer -notmatch "\$2,000") {
        Fail "Expected deductible answer to include `$2,000"
    }

    Pass "restricted user can answer Northwind Standard deductible"
}
catch {
    Fail "restricted Northwind RAG failed: $($_.Exception.Message)"
}

# 5. Internal user cannot access restricted Northwind detail
try {
    $result = Invoke-JsonPost `
        -uri "$BaseUrl/ask/rag" `
        -headers @{ "X-User-Email" = "internal.user@example.com" } `
        -bodyObject @{
            question = "What is the deductible for Northwind Standard?"
            source = "demo"
        }

    $restrictedSources = @(
        $result.sources |
        Where-Object { $_.classification_level -eq "restricted" }
    )

    if ($restrictedSources.Count -gt 0) {
        Fail "Internal user received restricted sources"
    }

    if ($result.answer -notmatch "not have enough authorized source material") {
        Fail "Expected authorized-source fallback for internal user"
    }

    Pass "internal user cannot access restricted Northwind detail"
}
catch {
    Fail "internal unauthorized access test failed: $($_.Exception.Message)"
}

Write-Host ""
Write-Host "Smoke tests passed." -ForegroundColor Green
