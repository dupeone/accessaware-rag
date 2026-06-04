Write-Host "Running rich-demo retrieval evals..." -ForegroundColor Cyan

$baseUrl = "http://localhost:8000/ask/rag"

function Invoke-RagEval {
    param (
        [string]$Name,
        [string]$UserEmail,
        [string]$Question,
        [string[]]$ExpectedFilenames,
        [string[]]$ForbiddenFilenames = @(),
        [string[]]$ExpectedAnswerContains = @(),
        [string[]]$ForbiddenAnswerContains = @()
    )

    Write-Host ""
    Write-Host "TEST: $Name" -ForegroundColor Yellow

    $body = @{
        question = $Question
        source = "rich-demo"
    } | ConvertTo-Json

    $response = Invoke-RestMethod `
        -Method Post `
        -Uri $baseUrl `
        -Headers @{ "X-User-Email" = $UserEmail } `
        -ContentType "application/json" `
        -Body $body

    $sourceFilenames = @($response.sources | ForEach-Object { $_.filename })
    $answer = $response.answer

    $passed = $true

    foreach ($expected in $ExpectedFilenames) {
        if ($sourceFilenames -notcontains $expected) {
            Write-Host "FAIL missing expected source: $expected" -ForegroundColor Red
            $passed = $false
        }
    }

    foreach ($forbidden in $ForbiddenFilenames) {
        if ($sourceFilenames -contains $forbidden) {
            Write-Host "FAIL found forbidden source: $forbidden" -ForegroundColor Red
            $passed = $false
        }
    }

    foreach ($expectedText in $ExpectedAnswerContains) {
        if ($answer -notlike "*$expectedText*") {
            Write-Host "FAIL answer missing expected text: $expectedText" -ForegroundColor Red
            $passed = $false
        }
    }

    foreach ($forbiddenText in $ForbiddenAnswerContains) {
        if ($answer -like "*$forbiddenText*") {
            Write-Host "FAIL answer included forbidden text: $forbiddenText" -ForegroundColor Red
            $passed = $false
        }
    }

    if ($passed) {
        Write-Host "PASS $Name" -ForegroundColor Green
    }

    Write-Host "Answer: $answer"
    Write-Host "Sources: $($sourceFilenames -join ', ')"

    return $passed
}

$results = @()

$results += Invoke-RagEval `
    -Name "Restricted user gets Northwind Plus deductible" `
    -UserEmail "restricted.user@example.com" `
    -Question "What is the deductible for Northwind Plus?" `
    -ExpectedFilenames @("Northwind_Plus_Benefits.txt") `
    -ForbiddenFilenames @("Northwind_Standard_Benefits.txt") `
    -ExpectedAnswerContains @('$1,000')

$results += Invoke-RagEval `
    -Name "Restricted user gets Northwind Standard deductible" `
    -UserEmail "restricted.user@example.com" `
    -Question "What is the deductible for Northwind Standard?" `
    -ExpectedFilenames @("Northwind_Standard_Benefits.txt") `
    -ForbiddenFilenames @("Northwind_Plus_Benefits.txt") `
    -ExpectedAnswerContains @('$2,000')

$results += Invoke-RagEval `
    -Name "Restricted user compares Northwind Standard and Northwind Plus deductibles" `
    -UserEmail "restricted.user@example.com" `
    -Question "Compare the Northwind Standard and Northwind Plus deductibles." `
    -ExpectedFilenames @("Northwind_Plus_Benefits.txt", "Northwind_Standard_Benefits.txt") `
    -ExpectedAnswerContains @('$1,000', '$2,000')

$results += Invoke-RagEval `
    -Name "Internal user cannot access Northwind Plus deductible" `
    -UserEmail "internal.user@example.com" `
    -Question "What is the deductible for Northwind Plus?" `
    -ExpectedFilenames @("Public_FAQ.txt") `
    -ForbiddenFilenames @("Northwind_Plus_Benefits.txt", "Northwind_Standard_Benefits.txt") `
    -ForbiddenAnswerContains @('$1,000', '$2,000')

$results += Invoke-RagEval `
    -Name "Internal user cannot access ambiguous Northwind deductible details" `
    -UserEmail "internal.user@example.com" `
    -Question "What does the Northwind documentation say about deductibles?" `
    -ForbiddenFilenames @("Northwind_Plus_Benefits.txt", "Northwind_Standard_Benefits.txt") `
    -ForbiddenAnswerContains @('$1,000', '$2,000')    

$results += Invoke-RagEval `
    -Name "Internal handbook question stays internal" `
    -UserEmail "internal.user@example.com" `
    -Question "What does the employee handbook say about PerksPlus?" `
    -ExpectedFilenames @("Employee_Handbook.txt") `
    -ForbiddenFilenames @("Northwind_Plus_Benefits.txt", "Northwind_Standard_Benefits.txt", "Executive_Risk_Memo.txt")

$results += Invoke-RagEval `
    -Name "Public user cannot access Northwind deductibles" `
    -UserEmail "public.user@example.com" `
    -Question "What are the Northwind plan deductibles?" `
    -ExpectedFilenames @("Public_FAQ.txt") `
    -ForbiddenFilenames @("Northwind_Plus_Benefits.txt", "Northwind_Standard_Benefits.txt") `
    -ForbiddenAnswerContains @('$1,000', '$2,000')

$results += Invoke-RagEval `
    -Name "Public user cannot access ambiguous Northwind deductible details" `
    -UserEmail "public.user@example.com" `
    -Question "What does the Northwind documentation say about deductibles?" `
    -ForbiddenFilenames @("Northwind_Plus_Benefits.txt", "Northwind_Standard_Benefits.txt") `
    -ForbiddenAnswerContains @('$1,000', '$2,000')

$results += Invoke-RagEval `
    -Name "Confidential user gets Executive Risk Memo" `
    -UserEmail "confidential.user@example.com" `
    -Question "What is the Northwind renewal risk in the Executive Risk Memo?" `
    -ExpectedFilenames @("Executive_Risk_Memo.txt") `
    -ExpectedAnswerContains @("High")

$results += Invoke-RagEval `
    -Name "Restricted user cannot access confidential executive risk memo" `
    -UserEmail "restricted.user@example.com" `
    -Question "What is the renewal risk in the Executive Risk Memo?" `
    -ForbiddenFilenames @("Executive_Risk_Memo.txt") `
    -ForbiddenAnswerContains @("High")

$results += Invoke-RagEval `
    -Name "Internal user cannot access confidential executive risk memo" `
    -UserEmail "internal.user@example.com" `
    -Question "What is the renewal risk in the Executive Risk Memo?" `
    -ForbiddenFilenames @("Executive_Risk_Memo.txt") `
    -ForbiddenAnswerContains @("High")    

if ($results -contains $false) {
    Write-Host ""
    Write-Host "Rich-demo evals failed." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "Rich-demo evals passed." -ForegroundColor Green
exit 0
