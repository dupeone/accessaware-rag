# Ingestion

## Goal

The ingestion pipeline converts enterprise documents into searchable, access-controlled chunks.

Supported input types:

- `.txt`
- `.docx`
- text-based `.pdf`

The pipeline intentionally defers OCR/scanned PDFs to avoid scope creep and unreliable extraction.

## Current flow

```text
upload file
  -> validate file type
  -> extract text
  -> normalize text
  -> create document metadata
  -> chunk text
  -> estimate token counts
  -> embed chunks
  -> store chunks + embeddings
  -> write safe audit event
```

## Supported formats

| Format | Status | Extraction approach | Notes |
|---|---:|---|---|
| `.txt` | Done | Plain text decoding | Baseline path. |
| `.docx` | Done | Word paragraph extraction | Common enterprise policy format. |
| Text-based `.pdf` | Done | PDF text extraction | Good for generated PDFs. |
| Scanned/image-only PDF | Deferred | OCR required | Later only if needed. |
| `.doc` | Deferred | Legacy binary parsing/conversion | Out of current scope. |

## Metadata stored

Document-level metadata:

- filename
- content type
- source
- classification level
- SHA-256 hash
- timestamps

Chunk-level metadata:

- document ID
- chunk index
- content
- token count
- embedding vector
- created timestamp

## Upload API notes

For multipart uploads, send metadata as form fields.

Correct shape:

```powershell
curl.exe -X POST "http://localhost:8000/documents/upload" `
  -H "X-User-Email: confidential.user@example.com" `
  -F "file=@example.docx" `
  -F "source=upload" `
  -F "classification_level=internal"
```

Avoid passing `source` and `classification_level` as query parameters if the endpoint expects `Form(...)` fields.

## Text extraction service

The text extraction logic should stay outside the API route.

Reason:

- keeps routes readable
- makes future formats easier to add
- isolates parser-specific errors
- keeps security checks easier to review

## Chunking

Current chunking is paragraph/sentence-aware character chunking.

It is acceptable for the current milestone.

Future chunking direction:

- token-aware chunks
- 512 to 1,024 target tokens
- 10% to 20% overlap
- preserve paragraph/sentence boundaries
- preserve headings/sections/pages when parsers expose them

## Token count

`DocumentChunk.token_count` is currently useful metadata for debugging and future budget planning.

Current token count may be approximate depending on implementation.

Future token-aware chunking should populate true tokenizer-based counts.

## Security considerations

New ingestion formats must feed into the same security pipeline.

Do not create a bypass path where uploaded content can be retrieved or sent to the LLM without classification and grant filtering.

Security rule:

```text
all ingested documents must have classification metadata
all retrieval paths must enforce authorization before ranking/answering
```

## PHI/privacy considerations

For real PHI or regulated sensitive content, ingestion should eventually add privacy-by-design controls:

```text
detect sensitive identifiers
  -> redact/tokenize before chunking
  -> embed approved content only
  -> store policy metadata
  -> route model calls based on document sensitivity
```

Example placeholder strategy:

```text
Jane Smith was admitted on 2026-05-01
-> <PATIENT_1> was admitted on <DATE_1>
```

This can preserve semantic usefulness while reducing raw PHI exposure.

## Deferred ingestion features

- OCR/scanned PDFs.
- Table extraction.
- Excel/CSV ingestion.
- PowerPoint ingestion.
- layout-aware PDF parsing.
- parser status tracking: pending, processing, ready, failed.
- async/background ingestion.
- page/section-level source metadata.
