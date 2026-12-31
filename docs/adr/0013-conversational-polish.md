# ADR 0013 — Conversational polish: scope, condensing, regenerate, stop, summary

## Status
Accepted (Phase 11)

## Context
Phase 9 chat answered each question independently. Follow-ups such as "and
liabilities?" retrieved on the literal phrase, conversations always searched the
whole workspace, the model had no memory beyond a raw tail of messages, and
users could neither re-ask nor interrupt a generation.

## Decision

1. **Follow-up condensing.** A `condense` node runs between the supervisor and
   retrieval. With `GEMINI_API_KEY` it rewrites the follow-up into a standalone
   query using the last turns (strict JSON `{"query": ...}`); without a key or
   on failure it returns the original question. `generate` still receives the
   original question plus history so the reply addresses the user's wording.
2. **Document scope.** `conversations.doc_scope` (already in the schema) is now
   enforced: the retrieval dependency passes `SearchFilters(document_ids=scope)`
   into hybrid search, which filters both Pinecone metadata and the BM25
   document join. The chat sidebar lets users tick documents before creating a
   conversation; the active scope is shown as a badge.
3. **Regenerate.** `POST /conversations/{id}/regenerate` deletes the most recent
   assistant message (citations cascade), then re-runs the last user question
   with `persist_user=False` so the transcript keeps one user turn. The UI
   replaces the last bubble with the new answer.
4. **Stop.** `run_turn` accepts an `asyncio.Event`. The WebSocket runs the turn
   as a task while watching for a `{"type":"stop"}` frame; the event is checked
   after the graph, before each token chunk, before citations and before the
   persistence transaction. Cancellation raises `TurnCancelled`; the socket
   emits `{"type":"stopped"}` and no assistant message is stored (the user
   message was already committed, as in normal turns). Extra content received
   mid-turn is queued and processed next.
5. **Memory summary.** Migration 0009 adds `conversations.summary`. After a turn
   that leaves more than 14 messages, the oldest turns (all but the last 6) are
   summarised in ≤150 words and stored; the next prompt starts with
   `Summary of earlier turns: …`. Summarisation is best-effort, requires the LLM
   key, and never blocks the turn's persistence.
6. **Compatibility.** The REST message endpoint and WS fallback remain
   unchanged. `ConversationSummary` responses now include `doc_scope`.

## Consequences
- Follow-ups resolve pronouns in practice (with a key); without one they degrade
  to raw-question retrieval rather than guessing.
- Scope filtering is deterministic in both retrieval paths and is visible in
  API responses (`filters.document_ids`).
- A stopped turn leaves an unanswered user message; regenerating provides the
  retry path without duplicating the question.
- Summary folding keeps prompt size bounded for long threads; the full
  transcript is still stored.
