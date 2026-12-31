# ADR 0010 — Retrieval telemetry and the RAG eval harness

## Status
Accepted (Phase 8.5)

## Context
Retrieval quality and latency were invisible: there was no way to answer "is
search getting slower?", "how often does BM25 carry the result?", or "did a
prompt/model change regress recall?" without ad-hoc scripts.

## Decision

1. **Append-only telemetry.** Every successful search writes one row to
   `retrieval_events` (migration 0008): org, workspace, user, raw and rewritten
   query, dense/BM25 hit counts, result count, rerank flag, latency, and the top
   five chunk ids. Writes are best-effort — telemetry failure never fails a
   search.
2. **RLS on telemetry.** The table is tenant-scoped like every other
   organization-owned table (policy + grants in the same migration).
3. **Aggregate endpoint.** `GET /organizations/{id}/retrieval/stats?days=N`
   (owner/admin) returns search count, zero-result count, averages, p50/p95
   latency and rerank rate using `percentile_cont`.
4. **Analytics UI.** `/analytics` renders those aggregates with a day selector
   and an explicit "owner/admin only" state; the previously disabled nav item is
   now live.
5. **Golden-set evaluation.** `app/services/evaluation.py` scores
   `recall@k`, MRR, page validity and term coverage against a JSON golden file
   (`tests/fixtures/golden_retrieval.json`). Thresholds are data, not code, and
   default to recall 0.8 / MRR 0.6 / page validity 0.9 / term coverage 0.8.
6. **Runner script.** `python -m scripts.eval_rag --org-id … --workspace-id …`
   executes the real hybrid search, prints a JSON report, and exits non-zero when
   the gate fails (`--no-gate` to observe only).
7. **CI scope.** Unit metrics and an end-to-end harness test (parse → fake embed
   → search → evaluate) run in the normal suite. Live-provider evals remain a
   manual/staging step because they require Gemini/Pinecone credentials.

## Consequences
- Prompt, chunking or reranker changes can be compared with one command.
- Telemetry grows append-only; retention/rollup will be handled with the rest of
  the data lifecycle (Phase 14).
- The eval harness uses retrieval only, not generated answers; faithfulness
  scoring (ragas) arrives with Phase 9 once an answer generator exists.
