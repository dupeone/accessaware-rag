# Retrieval Pipeline

## Goal

The retrieval pipeline should return useful context while preserving the security invariant:

> Only authorized chunks may become candidates for answer generation.

Retrieval quality is improved after authorization, not before it.

## Current pipeline

```text
authorized base query
  -> vector seed candidates
  -> keyword candidates
  -> neighbor expansion within authorized documents
  -> dedupe by chunk id
  -> heuristic rerank
  -> optional filename phrase pruning for specific questions
  -> final context limit
```

## Step 1: Authorized base query

The retrieval service starts from documents/chunks the user is allowed to access.

Authorization combines:

- clearance/classification gate
- user/group/document grants
- optional source filter

This prevents unauthorized chunks from entering vector ranking, keyword matching, neighbor expansion, reranking, or prompt construction.

## Step 2: Vector seed candidates

The user's question is embedded and compared against authorized chunk embeddings using pgvector.

The goal is semantic recall.

Example good matches:

- question mentions deductible
- chunk discusses annual deductible
- question uses different phrasing than source text

## Step 3: Keyword candidates

Keyword candidates supplement vector retrieval.

They help with exact terms like:

- plan names
- dollar amounts
- policy IDs
- dates
- acronyms
- document names

Current implementation is prototype-scale and can later move to:

- Postgres full-text search
- BM25-style ranking
- `pg_trgm`
- hybrid retrieval scoring

## Step 4: Neighbor expansion

A semantically relevant chunk may not contain all necessary context.

Neighbor expansion adds adjacent chunks from the same authorized document.

Security rule:

```text
only expand neighbors from the same authorized document
```

This improves answer completeness without weakening access control.

## Step 5: Dedupe

After combining vector, keyword, and neighbor candidates, chunks are deduped by chunk ID.

This prevents repeated chunks from dominating context.

## Step 6: Heuristic reranking

Current reranking is local and heuristic-based.

Useful signals include:

- cleaned question terms
- adjacent question phrases
- filename phrase matches
- underscore-normalized filename matches
- money/deductible terms for benefit questions
- multi-document question detection

The purpose is not to create a general-purpose search engine. It is to improve demo reliability while avoiding hardcoded corpus-specific logic.

## Step 7: Filename phrase pruning

Filename/entity matching can help specific questions.

Example:

```text
Question: What is the deductible for Northwind Plus?
Preferred source: Northwind_Plus_Benefits.txt
```

But filename pruning can hurt broad or comparison questions.

Rule:

```text
Use filename preference for specific questions.
Avoid aggressive pruning for broad/multi-document questions.
```

## Step 8: Final context limit

The final context limit controls how many chunks are sent to the answer model.

The system may inspect more authorized candidates than it returns.

This balances:

- answer quality
- token cost
- response speed
- source clarity

## Source metadata dedupe

The answer model can receive multiple chunks from the same document, but the API response should avoid showing the same file repeatedly.

Current behavior dedupes response source metadata by document while preserving full chunk context for the answer model.

Future improvement:

```text
source document
  -> citations: [Source 1, Source 2]
  -> chunk IDs: [...]
```

## Eval philosophy

Retrieval evals should prove both quality and safety.

Useful eval dimensions:

- exact entity question retrieves correct source
- comparison question retrieves multiple correct sources
- internal user cannot answer restricted question
- public user receives fallback
- restricted user cannot access confidential memo
- ambiguous question does not leak restricted/confidential values
- semantically similar unauthorized documents are blocked

## Future improvements

### Adaptive authorized retrieval

Potential pattern:

```text
fetch authorized candidates
-> if too few good candidates remain, expand candidate pool
-> stop at max limit or sufficient context
```

Since AccessAware already filters before retrieval, adaptive expansion should be framed as broadening the authorized search pool, not retrieving unauthorized content and then relying on the model.

Useful audit metadata:

- seed candidate limit
- keyword candidate limit
- candidate count before rerank
- final context count
- expansion attempts

### Reranker abstraction

Future structure:

```text
Reranker
  -> HeuristicReranker
  -> LocalModelReranker
  -> ExternalModelReranker
```

Policy requirement:

```text
external reranking must be blocked for PHI/sensitive documents unless explicitly approved
```

### Token-aware chunking

Current chunking is character-based with paragraph/sentence preference.

Future direction:

- 512 to 1,024 token chunks
- 10% to 20% overlap
- preserve paragraph/sentence boundaries
- preserve section/page metadata where available
