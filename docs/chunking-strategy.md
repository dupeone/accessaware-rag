# Chunking Strategy

## Current State

AccessAware RAG currently uses simple character-based chunking:

- 800 characters per chunk
- 120 characters overlap
- fixed sliding window
- no token counting
- no paragraph or sentence awareness

This was acceptable for the upload/security milestone because it was simple, predictable, and easy to test.

## Problem

Character-based chunking can split important meaning across chunks.

Examples:

- dollar amounts
- plan names
- policy conditions
- security requirements
- legal/regulatory language
- headings separated from the text they describe

This can reduce retrieval quality even when authorization is correct.

## Goal

Improve retrieval quality without weakening the security model.

Chunking should improve how documents are divided, but authorization must still happen before retrieval and before model context is built.

## Target Strategy

Use deterministic recursive chunking:

1. Normalize text
2. Prefer paragraph boundaries
3. Prefer sentence boundaries
4. Fall back to word/character splitting only when necessary
5. Use modest overlap
6. Populate token_count later
7. Preserve document_id and chunk_index

## Initial Settings

Target future direction:

- 500-900 token chunks
- roughly 15% overlap
- paragraph-aware
- sentence-aware
- token-aware fallback

For the first refactor, we may keep the public function simple and use approximate token counting before adding a tokenizer dependency.

## Non-Goals For Now

Do not add semantic chunking yet.

Do not add LLM-based chunking yet.

Do not add .docx ingestion in the same change.

Do not change authorization behavior.

## Why Not Semantic Chunking Yet?

Semantic chunking may help later, but it adds complexity, cost, threshold tuning, and evaluation burden.

AccessAware RAG should first use a deterministic, auditable chunking strategy that is easy to explain and test.

## Future Steps

1. Improve current .txt chunking
2. Add token_count population
3. Add chunking tests
4. Add retrieval evaluation tests
5. Then add .docx ingestion
6. Later compare semantic or hybrid chunking strategies

## Page and Document Boundary Handling

The current chunker operates on a single normalized text string. It does not understand pages, sections, or layout.

This is acceptable for the current .txt milestone.

For future PDF ingestion, extraction should preserve page metadata separately from chunk text. Chunks should ideally store page_start and page_end so citations can point back to source pages. Paragraphs should not be split only because a PDF page changed.

For future DOCX ingestion, section headings and paragraph metadata should be preferred over page-based chunking because Word documents have stronger logical structure than PDFs.

Overlap helps preserve local context across chunk boundaries, but it is not a substitute for section/page metadata.
