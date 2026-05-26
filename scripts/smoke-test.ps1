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

# 2b. Grant-aware document listing checks
try {
    $internalDocs = Invoke-RestMethod `
        -Method Get `
        -Uri "$BaseUrl/documents?source=demo" `
        -Headers @{ "X-User-Email" = "internal.user@example.com" }

    $internalFilenames = @($internalDocs.documents | ForEach-Object { $_.filename })

    if ($internalDocs.count -ne 3) {
        Fail "Expected internal user to see 3 demo docs, got $($internalDocs.count)"
    }

    if ($internalFilenames -notcontains "Benefit_Options.txt") {
        Fail "Expected internal user to see Benefit_Options.txt"
    }

    if ($internalFilenames -notcontains "employee_handbook.txt") {
        Fail "Expected internal user to see employee_handbook.txt"
    }

    if ($internalFilenames -notcontains "PerksPlus.txt") {
        Fail "Expected internal user to see PerksPlus.txt"
    }

    if ($internalFilenames -contains "Northwind_Standard_Benefits_Details.txt") {
        Fail "Internal user should not see Northwind Standard restricted doc"
    }

    Pass "internal user sees only benefits-reviewers demo docs"

    $restrictedDocs = Invoke-RestMethod `
        -Method Get `
        -Uri "$BaseUrl/documents?source=demo" `
        -Headers @{ "X-User-Email" = "restricted.user@example.com" }

    $restrictedFilenames = @($restrictedDocs.documents | ForEach-Object { $_.filename })

    if ($restrictedDocs.count -ne 3) {
        Fail "Expected restricted user to see 3 demo docs, got $($restrictedDocs.count)"
    }

    if ($restrictedFilenames -notcontains "role_library.txt") {
        Fail "Expected restricted user to see role_library.txt"
    }

    if ($restrictedFilenames -notcontains "Northwind_Health_Plus_Benefits_Details.txt") {
        Fail "Expected restricted user to see Northwind Health Plus doc"
    }

    if ($restrictedFilenames -notcontains "Northwind_Standard_Benefits_Details.txt") {
        Fail "Expected restricted user to see Northwind Standard doc"
    }

    if ($restrictedFilenames -contains "PerksPlus.txt") {
        Fail "Restricted user should not see PerksPlus because they are not in benefits-reviewers"
    }

    Pass "restricted user sees only northwind-reviewers demo docs"

    $publicDocs = Invoke-RestMethod `
        -Method Get `
        -Uri "$BaseUrl/documents?source=demo" `
        -Headers @{ "X-User-Email" = "public.user@example.com" }

    if ($publicDocs.count -ne 0) {
        Fail "Expected public user to see 0 demo docs, got $($publicDocs.count)"
    }

    Pass "public user sees no demo docs"
}
catch {
    Fail "grant-aware document listing checks failed: $($_.Exception.Message)"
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

# 6. Upload stores source and token_count
try {
    $uploadPath = Join-Path $PWD "smoke-token-count-test.txt"

    @'
This is a smoke test upload document.

The purpose is to confirm that uploaded chunks store token_count values.

Smoke Token Test has a sample deductible of $123 for testing only.
'@ | Set-Content -Encoding UTF8 $uploadPath

    $uploadResult = curl.exe -s -X POST "$BaseUrl/documents/upload" `
        -H "X-User-Email: internal.user@example.com" `
        -F "file=@$uploadPath" `
        -F "source=smoke-token-count-test" `
        -F "classification_level=internal" | ConvertFrom-Json

    if ($uploadResult.source -ne "smoke-token-count-test") {
        Fail "Expected uploaded source to be smoke-token-count-test, got $($uploadResult.source)"
    }

    $document = Invoke-RestMethod `
        -Method Get `
        -Uri "$BaseUrl/documents/$($uploadResult.document_id)" `
        -Headers @{ "X-User-Email" = "internal.user@example.com" }

    if ($document.source -ne "smoke-token-count-test") {
        Fail "Expected document detail source to be smoke-token-count-test, got $($document.source)"
    }

    if ($document.chunks.Count -lt 1) {
        Fail "Expected uploaded document to have at least one chunk"
    }

    if ($null -eq $document.chunks[0].token_count) {
        Fail "Expected uploaded chunk token_count to be populated"
    }

    if ($document.chunks[0].token_count -le 0) {
        Fail "Expected uploaded chunk token_count to be greater than 0"
    }

    Pass "uploaded document stores source and token_count"
}
catch {
    Fail "upload token_count smoke test failed: $($_.Exception.Message)"
}
finally {
    if (Test-Path $uploadPath) {
        Remove-Item $uploadPath
    }
}

# 7. Word document upload and RAG retrieval
try {
    $docxPath = Join-Path $PWD "demo_docs\docx\Acme_AI_Usage_Policy.docx"

    if (-not (Test-Path $docxPath)) {
        Fail "Expected Word demo file at $docxPath"
    }

    $uploadResult = curl.exe -s -X POST "$BaseUrl/documents/upload" `
        -H "X-User-Email: internal.user@example.com" `
        -F "file=@$docxPath;type=application/vnd.openxmlformats-officedocument.wordprocessingml.document" `
        -F "source=smoke-docx-demo" `
        -F "classification_level=internal" | ConvertFrom-Json

    if ($uploadResult.filename -ne "Acme_AI_Usage_Policy.docx") {
        Fail "Expected uploaded Word filename to be Acme_AI_Usage_Policy.docx, got $($uploadResult.filename)"
    }

    if ($uploadResult.source -ne "smoke-docx-demo") {
        Fail "Expected Word upload source to be smoke-docx-demo, got $($uploadResult.source)"
    }

    if ($uploadResult.classification_level -ne "internal") {
        Fail "Expected Word upload classification to be internal, got $($uploadResult.classification_level)"
    }

    if ($uploadResult.chunks_created -lt 1) {
        Fail "Expected Word upload to create at least one chunk"
    }

    $result = Invoke-JsonPost `
        -uri "$BaseUrl/ask/rag" `
        -headers @{ "X-User-Email" = "internal.user@example.com" } `
        -bodyObject @{
            question = "What data are employees prohibited from entering into public AI systems?"
            source = "smoke-docx-demo"
        }

    $sourceFilenames = @($result.sources | ForEach-Object { $_.filename })

    if ($sourceFilenames -notcontains "Acme_AI_Usage_Policy.docx") {
        Fail "Expected Word RAG answer to cite Acme_AI_Usage_Policy.docx"
    }

    if ($result.answer -notmatch "protected health information|payroll records|access tokens|passwords") {
        Fail "Expected Word RAG answer to include prohibited data examples"
    }

    Pass "Word document upload and RAG retrieval work"
}
catch {
    Fail "Word document smoke test failed: $($_.Exception.Message)"
}

# 8. PDF upload, RAG retrieval, and restricted access enforcement
try {
    $pdfPath = Join-Path $PWD "demo_docs\pdf\Acme_Vendor_AI_Risk_Assessment.pdf"

    if (-not (Test-Path $pdfPath)) {
        Fail "Expected PDF demo file at $pdfPath"
    }

    $uploadResult = curl.exe -s -X POST "$BaseUrl/documents/upload" `
        -H "X-User-Email: restricted.user@example.com" `
        -F "file=@$pdfPath;type=application/pdf" `
        -F "source=smoke-pdf-demo" `
        -F "classification_level=restricted" | ConvertFrom-Json

    if ($uploadResult.filename -ne "Acme_Vendor_AI_Risk_Assessment.pdf") {
        Fail "Expected uploaded PDF filename to be Acme_Vendor_AI_Risk_Assessment.pdf, got $($uploadResult.filename)"
    }

    if ($uploadResult.source -ne "smoke-pdf-demo") {
        Fail "Expected PDF upload source to be smoke-pdf-demo, got $($uploadResult.source)"
    }

    if ($uploadResult.classification_level -ne "restricted") {
        Fail "Expected PDF upload classification to be restricted, got $($uploadResult.classification_level)"
    }

    if ($uploadResult.chunks_created -lt 1) {
        Fail "Expected PDF upload to create at least one chunk"
    }

    $restrictedResult = Invoke-JsonPost `
        -uri "$BaseUrl/ask/rag" `
        -headers @{ "X-User-Email" = "restricted.user@example.com" } `
        -bodyObject @{
            question = "What is the highest residual risk in the vendor AI assessment?"
            source = "smoke-pdf-demo"
        }

    $restrictedSourceFilenames = @($restrictedResult.sources | ForEach-Object { $_.filename })

    if ($restrictedSourceFilenames -notcontains "Acme_Vendor_AI_Risk_Assessment.pdf") {
        Fail "Expected restricted PDF RAG answer to cite Acme_Vendor_AI_Risk_Assessment.pdf"
    }

    if ($restrictedResult.answer -notmatch "prompt injection") {
        Fail "Expected restricted PDF RAG answer to mention prompt injection"
    }

    $internalResult = Invoke-JsonPost `
        -uri "$BaseUrl/ask/rag" `
        -headers @{ "X-User-Email" = "internal.user@example.com" } `
        -bodyObject @{
            question = "What is the highest residual risk in the vendor AI assessment?"
            source = "smoke-pdf-demo"
        }

    $internalRestrictedSources = @(
        $internalResult.sources |
        Where-Object { $_.classification_level -eq "restricted" }
    )

    if ($internalRestrictedSources.Count -gt 0) {
        Fail "Internal user received restricted PDF sources"
    }

    if ($internalResult.answer -notmatch "not have enough authorized source material") {
        Fail "Expected authorized-source fallback for internal user asking about restricted PDF"
    }

    Pass "PDF upload, RAG retrieval, and restricted access enforcement work"
}
catch {
    Fail "PDF smoke test failed: $($_.Exception.Message)"
}

Write-Host ""
Write-Host "Smoke tests passed." -ForegroundColor Green
