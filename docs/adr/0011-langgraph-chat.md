# ADR 0011 — LangGraph chat: supervisor, retrieval, answer, verification

## Status
Accepted (Phase 9)

## Context
Search returned evidence but no answer. We needed a bounded agent loop that
produces cited prose, refuses to invent, and persists conversations — without
introducing six agents where one graph with clear modes is enough.

## Decision

1. **One graph, four working nodes** (`app/agents/graph.py`):
   `supervisor → retrieve → generate → verify`, with a single conditional
   `repair` loop. Extraction/comparison remain tools of later phases.
2. **Routing is deterministic.** Supervisor uses a greeting regex and empty
   check; everything else is `qa`. No LLM hop for routing (latency + cost), and
   the route is visible in state for debugging.
3. **Retrieval reuses Phase 8.** `build_dependencies` binds
   `hybrid_search(workspace, question)` and maps hits to evidence dicts with
   chunk/document ids, title, page range and text.
4. **Answers are structured.** The prompt demands JSON
   `{answer, citations:[{source, quote}], insufficient_evidence}` and forbids
   outside knowledge. Source indices are resolved back to chunks server-side;
   unknown indices are dropped.
5. **Honest fallback.** Without `GEMINI_API_KEY` (or on invalid JSON) the graph
   produces an **extractive** answer: the first sentences of the top two chunks,
   cited verbatim. If there is no evidence the answer is the
   "could not find supporting evidence" refusal.
6. **Verification is deterministic**, not LLM-based
   (`app/agents/verification.py`): normalise punctuation/whitespace, accept an
   exact substring, otherwise require ≥90% token coverage in the cited chunk.
   Grounding = verified citations / citations. `verified` requires grounding ≥
   `CHAT_GROUNDING_THRESHOLD` (0.6).
7. **Single repair attempt.** If grounding is low, the LLM is available, and no
   repair has run, the graph re-asks with explicit feedback; verification runs
   again. Extractive answers never loop.
8. **Checkpointing.** `AsyncPostgresSaver` (psycopg pool, owner connection,
   `setup()` on first use) with a `MemorySaver` fallback. Thread id is the
   conversation id. `CHAT_CHECKPOINTER=false` is used in tests.
9. **Persistence.** User message is stored before generation; the assistant
   message, `message_citations` (page, quote, verified) and usage metadata
   (`mode`, `grounding`, `verified`) commit after verification. Conversation
   title is seeded from the first question; `updated_at` moves on each turn.
10. **Transport.** `POST /conversations/{id}/messages` is synchronous; the
    preferred path is `WS /ws/chat/{id}` with events:
    `status → token* → citations → done` (or `error`). The socket authenticates
    from the `id_access` cookie (query token allowed for tooling) and verifies
    the Redis session before accepting. Tokens are emitted after the answer is
    verified, so unverified text is never streamed as final.
11. **Dev fallback.** If the WebSocket cannot connect, the UI falls back to the
    REST endpoint and shows a banner.

## Consequences
- Every answer is page-cited and flagged verified/unverified in the UI.
- Conversation history feeds the prompt (last `CHAT_HISTORY_TURNS` turns) but
  retrieval uses only the current question; follow-up rewriting is a Phase 11
  improvement.
- `doc_scope` exists in the schema but workspace-wide scope is used for now.
- Real token streaming from the model is not implemented; verified answer text
  is chunked for display. The graph/checkpointer and WS protocol are ready for
  true streaming later.
