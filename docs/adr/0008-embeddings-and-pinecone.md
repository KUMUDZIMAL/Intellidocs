# ADR 0008 — Embeddings and Pinecone indexing

## Status
Accepted (Phase 7)

## Context
Parsed chunks need vectors for retrieval, but embedding calls are slow, rate
limited, and paid. The platform must survive missing API keys, transient 429s,
model changes, and broker restarts without corrupting document state.

## Decision

1. **Provider abstraction.** `Embedder` protocol with a Gemini REST
   implementation (`gemini-embedding-001`, `outputDimensionality=1536`,
   `batchEmbedContents`). Requests are split into `EMBEDDING_BATCH_SIZE`
   (default 50), retried on 429/5xx with exponential backoff, and dimension
   checked on every vector. Unsupported providers fail loudly.
2. **Separate embed queue.** Ingestion publishes `embed.document` after pages and
   chunks are committed. Embedding can therefore be retried or reindexed without
   re-parsing the PDF.
3. **Vector store abstraction.** `VectorStore` protocol with a Pinecone REST
   implementation (control-plane host lookup, upsert batches of 100, delete by
   `document_id` filter). `PINECONE_HOST` bypasses the lookup for tests or pinned
   indexes. This keeps a pgvector fallback cheap to add.
4. **Namespaces.** One namespace per tenant, `org_{org_id}`, plus `org_id` in
   metadata as defence in depth.
5. **Vector ids** are `{version_id}:{chunk_index}` — deterministic, idempotent
   upserts, and easy to delete by document.
6. **Metadata** mirrors retrieval filters: org, workspace, document, version,
   chunk index, page range, section, doc type, tags, created-at epoch, and the
   embedding model (so model migrations are detectable).
7. **State machine.** `parsed → embedding → ready`. Only chunks that are not
   embedded (or were embedded with a different model) are processed. A second run
   is a no-op. On failure the chunks are marked `failed`, the document returns to
   `parsed`, the job records the error, and Celery retries up to three times.
8. **Reindexing.** `python -m scripts.reindex --org-id <uuid> [--inline]` queues
   (or runs inline) every document with non-embedded chunks.
9. **No key, no outage.** A missing `GEMINI_API_KEY` or `PINECONE_API_KEY` fails
   the embed task only; upload and parsing remain healthy.

## Consequences
- Without keys, documents stop at `parsed`; the UI shows that plainly. Setting
  keys and reprocessing/reindexing completes indexing.
- Changing `EMBEDDING_MODEL` or `EMBEDDING_DIM` requires a new Pinecone index
  dimension; the model mismatch condition lets reindex converge without manual
  SQL.
- The API remains free of vector/LLM SDK dependencies; both are plain HTTP.
- Phase 8 consumes the same namespace and metadata for hybrid retrieval.
