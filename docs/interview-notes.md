# Interview Notes

## One-minute explanation

AccessAware RAG is a secure RAG backend for regulated enterprise documents. It supports `.txt`, Word, and text-based PDF ingestion, stores chunks and embeddings in PostgreSQL/pgvector, and answers questions using only authorized context. The key security design is that user clearance and document grants are enforced before vector retrieval, reranking, and LLM context construction, so unauthorized content is never sent to the model. It also writes safe audit metadata without logging prompts, answers, chunk text, or document content.

## Strong resume bullet

Built an authorization-aware RAG backend using FastAPI, PostgreSQL/pgvector, SQLAlchemy, and OpenAI APIs, supporting `.txt`, `.docx`, and text-based `.pdf` ingestion with document classification, group/document grants, grounded responses, source citations, retrieval evals, and privacy-conscious audit logging.

## Security-focused bullet

Designed retrieval controls that enforce user clearance and need-to-know document grants before vector ranking and LLM context construction, preventing unauthorized chunks from being retrieved, reranked, or included in grounded answer prompts.

## Retrieval-quality bullet

Improved retrieval quality without weakening access controls by expanding authorized candidate pools, adding keyword candidates, applying neighbor expansion within authorized documents, separating heuristic reranking into a service, deduping source metadata, and validating behavior with smoke tests and rich-demo evals.

## Audit/governance bullet

Added safe audit events for document and RAG activity, recording enforcement metadata such as access-control mode, allowed classifications, provider/model names, source document IDs, and result counts while avoiding prompts, generated answers, chunk text, embeddings, and sensitive document content.

## Architecture tradeoff talking point

I intentionally kept authorization in the backend retrieval path instead of relying on the LLM prompt. Prompt instructions are not a security boundary. The safer design is to resolve the user, apply classification and grant filters, retrieve only authorized chunks, and only then construct the LLM context.

## ReBAC talking point

The project started with classification filtering, but clearance alone is not enough in enterprise systems. A restricted user should not automatically see every restricted document. I added a need-to-know layer with users, groups, memberships, and document grants so access requires both classification clearance and document relationship eligibility.

## Provider-boundary talking point

Access control is necessary but not sufficient for PHI or highly sensitive content. Even authorized retrieved chunks may not be allowed to leave the environment. The roadmap includes policy-based provider routing, private/local model support, redaction before embedding, and retrieval-only mode for external-AI-disallowed documents.

## STAR seed: security design decision

Situation: Building a RAG backend for enterprise documents where different users should see different information.

Task: Prevent restricted or confidential documents from leaking through semantic retrieval.

Action: Added user clearance, document classification, group/document grants, shared access-control service, authorized retrieval filters before ranking, grounded answer fallback, and safe audit metadata.

Result: Smoke tests and rich-demo evals proved public/internal/restricted users receive different document sets, lower-clearance users do not receive restricted/confidential values, and authorized users still get grounded answers with citations.

## Good phrases

- authorization-before-retrieval
- model context as a security boundary
- safe audit metadata
- provider calls as data egress
- classification plus need-to-know grants
- grounded answers with insufficiency fallback
- retrieval quality without weakening authorization
- synthetic corpus with known facts and known access boundaries
- service boundaries for embeddings, retrieval, reranking, LLM generation, and audit logging

## Things not to overclaim

Do not say:

- production-ready PHI system
- full enterprise auth
- OCR support
- complete ReBAC/Zanzibar implementation
- perfect retrieval
- no external data egress risk

Say instead:

- local secure RAG prototype
- PHI-ready roadmap requires provider policy and private/local model routing
- prototype auth via `X-User-Email`
- text-based PDF support, OCR deferred
- SQL-native group/document grants inspired by enterprise ReBAC patterns
