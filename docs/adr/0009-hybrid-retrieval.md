# ADR 0009 — Hybrid retrieval and reranking

## Status
Accepted (Phase 8)

## Context
Dense-only retrieval misses exact identifiers (invoice numbers, clause names) and
BM25-only retrieval misses paraphrase. Users expect page-level citations and the
system must stay useful when Pinecone, Gemini, or Cohere is unavailable.

## Decision

1. **Two indexes, one answer.**
   - Dense: Pinecone query in namespace `org_{id}`, filtered by `workspace_id`
     (plus optional document ids/tags), embedding via
     `task_type=RETRIEVAL_QUERY`.
   - Sparse: ParadeDB `pg_search` BM25 on `chunks`, joined to `documents` so the
     workspace and soft-delete filters apply. `paradedb.score` orders results.
2. **Portable fallback.** Migration 0007 adds a generated `search_vector`
   (`to_tsvector('english', text)`) with a GIN index. If `pg_search` is missing or
   the query fails, retrieval retries with `websearch_to_tsquery` + `ts_rank_cd`.
3. **Query rewriting.** Optional Gemini call (`gemini-2.5-flash-lite`) asks for
   `{"rewritten_query": ...}` and preserves names, amounts and dates. No key or a
   failed call silently keeps the original query.
4. **Reciprocal Rank Fusion** with `k=60` merges the two ranked lists. Vector ids
   encode `{version_id}:{chunk_index}`; they are resolved back to current chunk
   rows (joined through `documents.current_version_id`) before fusion so stale
   vectors are ignored.
5. **Reranking is optional.** Cohere `rerank-v3.5` reranks up to
   `RAG_RERANK_CANDIDATES` texts and returns `RAG_FINAL_TOP_K`. Missing key,
   disabled flag, or an API error falls back to RRF ordering with `reranked=false`.
6. **Degradation is explicit.** Dense failures log and continue BM25-only; BM25
   failures fall back to tsvector; the response reports `dense_hits`,
   `bm25_hits`, `reranked` and per-stage timings.
7. **Citations.** Every hit carries document id/title, version, page range,
   section, chunk id and the component scores, so Phase 9/13 can verify claims.
8. **Tenant safety.** RLS applies to the BM25 join; Pinecone filters include
   `workspace_id`, and the namespace is per organization.

## Consequences
- Search quality improves without a second search cluster; ParadeDB runs in the
  existing Postgres image.
- The response shape doubles as a debug surface for retrieval tuning.
- BM25 is English-stemmed in the fallback; pg_search uses its own tokenizer.
- Embedding the query is the main latency source; results are returned without
  LLM answer generation (that is Phase 9).
