"""Hybrid retrieval: rewriting, dense + BM25, RRF fusion and reranking."""

from __future__ import annotations

import re
import time
import uuid
from typing import Any

import structlog
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.verification import citation_source_index, verify_citations
from app.auth.deps import Principal
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.enums import UsageKind
from app.db.models.chunk import Chunk
from app.db.models.document import Document
from app.db.models.retrieval_event import RetrievalEvent
from app.db.models.workspace import Workspace
from app.db.tenant import tenant_transaction
from app.schemas.search import SearchFilters, SearchHit, SearchRequest, SearchResponse
from app.services.embeddings import get_embedder
from app.services.llm import generate_json
from app.services.parsing import estimate_tokens
from app.services.reranker import get_reranker
from app.services.usage import record_usage_safe
from app.services.vectorstore import VectorMatch, get_vector_store, namespace_for_org

logger = structlog.get_logger(__name__)

_STOPWORDS = {
    "what",
    "when",
    "where",
    "which",
    "who",
    "whom",
    "whose",
    "why",
    "how",
    "did",
    "does",
    "was",
    "were",
    "are",
    "the",
    "and",
    "for",
    "from",
    "with",
    "this",
    "that",
    "these",
    "those",
    "about",
    "into",
    "over",
    "under",
    "have",
    "has",
    "had",
    "been",
    "will",
    "would",
    "could",
    "should",
    "there",
    "their",
    "them",
    "then",
    "than",
    "also",
    "not",
    "but",
    "can",
    "its",
    "our",
    "your",
    "his",
    "her",
    "all",
    "any",
    "more",
    "most",
}
_WORD_RE = re.compile(r"[A-Za-z0-9]+")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def _query_keywords(query: str) -> list[str]:
    words = [word.lower() for word in _WORD_RE.findall(query)]
    return [word for word in words if len(word) >= 3 and word not in _STOPWORDS]


def _best_sentence(text: str, keywords: list[str]) -> str | None:
    sentences = [
        part.strip() for part in _SENTENCE_RE.split(text.strip()) if len(part.strip()) >= 20
    ]
    if not sentences:
        return None
    if not keywords:
        return sentences[0]
    return max(
        sentences,
        key=lambda sentence: sum(1 for keyword in keywords if keyword in sentence.lower()),
    )


def _extractive_search_answer(
    query: str, results: list[SearchHit]
) -> tuple[str, list[dict[str, Any]]]:
    keywords = _query_keywords(query)
    parts: list[str] = []
    citations: list[dict[str, Any]] = []
    for hit in results[:2]:
        sentence = _best_sentence(hit.text, keywords)
        if not sentence:
            continue
        parts.append(sentence)
        citations.append(
            {
                "chunk_id": str(hit.chunk_id),
                "document_id": str(hit.document_id),
                "document_title": hit.document_title,
                "page_no": hit.page_start,
                "quote": sentence,
            }
        )
    if not parts:
        return (
            "I could not find supporting evidence for that question in this workspace.",
            [],
        )
    return " ".join(parts), citations


_INLINE_CITATION_RE = re.compile(
    r"\s*\[\s*(?:sources?\s*|S\s*)?\d+(?:\s*[,;]\s*(?:(?:sources?\s*|S\s*)?\d+))*\s*\]",
    re.IGNORECASE,
)
_SPACE_BEFORE_PUNCT_RE = re.compile(r"\s+([.,;:!?])")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")


def _strip_inline_citations(text: str) -> str:
    """Remove inline markers like [S1] so the answer reads as clean prose."""
    cleaned = _INLINE_CITATION_RE.sub("", text)
    cleaned = _SPACE_BEFORE_PUNCT_RE.sub(r"\1", cleaned)
    cleaned = _MULTI_SPACE_RE.sub(" ", cleaned)
    return cleaned.strip()


async def _generate_search_answer(
    query: str, results: list[SearchHit], settings: Settings
) -> dict[str, Any]:
    """Summarise the retrieved hits and verify every citation deterministically."""
    evidence = results[:6]
    sources = "\n\n".join(
        f"Source {index} ({hit.document_title}, page {hit.page_start})\n{str(hit.text)[:1400]}"
        for index, hit in enumerate(evidence, start=1)
    )
    prompt = (
        "You are IntelliDocs, an academic study assistant helping students and researchers "
        "understand documents. Answer the user's question directly in 1-3 sentences using ONLY "
        "the numbered sources.\n"
        "Rules:\n"
        "- Reference sources ONLY in the citations array, one entry per factual claim.\n"
        "- Do NOT put [S1], [1], (Source 1) or any other citation markers inside the answer "
        "text; write it as clean prose for a human reader.\n"
        "- If the user asks for a simpler explanation, use clear plain language while staying "
        "grounded in the sources.\n"
        "- Quotes must be copied verbatim from the source (max 40 words).\n"
        "- If the sources do not answer, set insufficient_evidence to true.\n"
        'Return JSON: {"answer": string, "citations": [{"source": 1, "quote": "..."}], '
        '"insufficient_evidence": false}\n\n'
        f"Sources:\n{sources}\n\nQuestion: {query}"
    )
    data = await generate_json(prompt=prompt, settings=settings)
    if not isinstance(data, dict) or not str(data.get("answer") or "").strip():
        answer, citations = _extractive_search_answer(query, results)
        return {
            "answer": answer,
            "answer_mode": "extractive",
            "answer_verified": True,
            "grounding": 1.0 if citations else 0.0,
            "answer_citations": [{**item, "verified": True} for item in citations],
            "tokens": estimate_tokens(answer),
        }

    answer = _strip_inline_citations(str(data.get("answer") or ""))
    insufficient = bool(data.get("insufficient_evidence"))
    mapped: list[dict[str, Any]] = []
    for citation in data.get("citations") or []:
        if not isinstance(citation, dict):
            continue
        source = citation_source_index(citation.get("source"))
        if source is None:
            continue
        index = source - 1
        if not 0 <= index < len(evidence):
            continue
        hit = evidence[index]
        quote = str(citation.get("quote") or "").strip()
        if not quote:
            continue
        mapped.append(
            {
                "chunk_id": str(hit.chunk_id),
                "document_id": str(hit.document_id),
                "document_title": hit.document_title,
                "page_no": hit.page_start,
                "quote": quote,
            }
        )

    verification_evidence = [{"chunk_id": str(hit.chunk_id), "text": hit.text} for hit in evidence]
    verified_citations, grounding = verify_citations(mapped, verification_evidence)
    verified = insufficient or (
        bool(verified_citations) and grounding >= settings.chat_grounding_threshold
    )
    return {
        "answer": answer,
        "answer_mode": "llm",
        "answer_verified": verified,
        "grounding": round(grounding, 3),
        "answer_citations": verified_citations,
        "tokens": estimate_tokens(prompt[:4000]) + estimate_tokens(answer),
    }


_pg_search_enabled = True


def reciprocal_rank_fusion(
    dense_ids: list[uuid.UUID], bm25_ids: list[uuid.UUID], *, k: int = 60
) -> dict[uuid.UUID, float]:
    """Standard RRF: sum 1/(k + rank) with 1-based ranks."""
    scores: dict[uuid.UUID, float] = {}
    for ranked in (dense_ids, bm25_ids):
        for rank, identifier in enumerate(ranked, start=1):
            scores[identifier] = scores.get(identifier, 0.0) + 1.0 / (k + rank)
    return scores


async def _rewrite_query(query: str, settings: Settings) -> str:
    if not settings.rag_rewrite_enabled or not settings.gemini_api_key:
        return query
    prompt = (
        "Rewrite the user's question for document retrieval. Preserve names, amounts, "
        "dates and section references. If it is already clear, keep it unchanged.\n"
        'Return JSON: {"rewritten_query": string, "keywords": string[]}\n'
        f"Question: {query}"
    )
    data = await generate_json(prompt=prompt, settings=settings)
    if not data:
        return query
    rewritten = str(data.get("rewritten_query") or "").strip()[:500]
    return rewritten or query


def _metadata_filter(workspace_id: uuid.UUID, filters: SearchFilters | None) -> dict[str, Any]:
    metadata: dict[str, Any] = {"workspace_id": {"$eq": str(workspace_id)}}
    if filters and filters.document_ids:
        metadata["document_id"] = {"$in": [str(item) for item in filters.document_ids]}
    if filters and filters.tags:
        metadata["tags"] = {"$in": list(filters.tags)}
    return metadata


def _bm25_sql(*, pg_search: bool, has_documents: bool, has_tags: bool) -> str:
    score = (
        "paradedb.score(chunks.id)"
        if pg_search
        else "ts_rank_cd(chunks.search_vector, websearch_to_tsquery('english', :query))"
    )
    match = (
        "chunks @@@ paradedb.parse(:query)"
        if pg_search
        else "chunks.search_vector @@ websearch_to_tsquery('english', :query)"
    )
    sql = f"""
        SELECT chunks.id AS chunk_id, {score} AS score
        FROM chunks
        JOIN documents ON documents.current_version_id = chunks.version_id
        WHERE documents.workspace_id = :workspace_id
          AND documents.deleted_at IS NULL
    """
    if has_documents:
        sql += " AND documents.id::text = ANY(:document_ids)"
    if has_tags:
        sql += " AND documents.tags && CAST(:tags AS text[])"
    sql += f" AND {match} ORDER BY score DESC LIMIT :limit"
    return sql


async def _bm25_search(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    workspace_id: uuid.UUID,
    query: str,
    filters: SearchFilters | None,
    limit: int,
) -> list[tuple[uuid.UUID, float]]:
    global _pg_search_enabled
    if not query.strip():
        return []

    params: dict[str, Any] = {
        "workspace_id": workspace_id,
        "query": query,
        "limit": limit,
    }
    has_documents = bool(filters and filters.document_ids)
    has_tags = bool(filters and filters.tags)
    if filters and filters.document_ids:
        params["document_ids"] = [str(item) for item in filters.document_ids]
    if filters and filters.tags:
        params["tags"] = list(filters.tags)

    async def run(pg_search: bool) -> list[tuple[uuid.UUID, float]]:
        async with tenant_transaction(session, org_id):
            rows = await session.execute(
                text(
                    _bm25_sql(pg_search=pg_search, has_documents=has_documents, has_tags=has_tags)
                ),
                params,
            )
            return [(row.chunk_id, float(row.score)) for row in rows]

    if _pg_search_enabled:
        try:
            return await run(pg_search=True)
        except DBAPIError as exc:
            message = str(exc).lower()
            if any(token in message for token in ("pg_search", "paradedb", "does not exist")):
                _pg_search_enabled = False
            logger.warning("bm25_pg_search_failed", error=str(exc)[:200])
    try:
        return await run(pg_search=False)
    except DBAPIError:
        logger.exception("bm25_fallback_failed")
        return []


async def _resolve_dense(
    session: AsyncSession, org_id: uuid.UUID, matches: list[VectorMatch]
) -> tuple[list[uuid.UUID], dict[uuid.UUID, float]]:
    """Map ``{version_id}:{chunk_index}`` vector ids to current chunk ids."""
    pairs: list[tuple[uuid.UUID, int, float]] = []
    for match in matches:
        version_part, _, index_part = match.id.rpartition(":")
        try:
            pairs.append((uuid.UUID(version_part), int(index_part), match.score))
        except ValueError:
            continue
    if not pairs:
        return [], {}
    versions = {version for version, _, _ in pairs}
    indexes = {index for _, index, _ in pairs}
    async with tenant_transaction(session, org_id):
        rows = (
            await session.execute(
                select(Chunk.id, Chunk.version_id, Chunk.chunk_index).where(
                    Chunk.version_id.in_(versions), Chunk.chunk_index.in_(indexes)
                )
            )
        ).all()
    lookup = {(row.version_id, row.chunk_index): row.id for row in rows}
    ids: list[uuid.UUID] = []
    scores: dict[uuid.UUID, float] = {}
    for version, index, score in pairs:
        chunk_id = lookup.get((version, index))
        if chunk_id is not None:
            ids.append(chunk_id)
            scores[chunk_id] = score
    return ids, scores


async def _load_chunks(
    session: AsyncSession, org_id: uuid.UUID, chunk_ids: list[uuid.UUID]
) -> dict[uuid.UUID, tuple[Chunk, Document]]:
    if not chunk_ids:
        return {}
    async with tenant_transaction(session, org_id):
        rows = (
            await session.execute(
                select(Chunk, Document)
                .join(Document, Document.current_version_id == Chunk.version_id)
                .where(Chunk.id.in_(chunk_ids), Document.deleted_at.is_(None))
            )
        ).all()
    return {chunk.id: (chunk, document) for chunk, document in rows}


def _build_hits(
    *,
    scores: dict[uuid.UUID, float],
    chunks: dict[uuid.UUID, tuple[Chunk, Document]],
    dense: dict[uuid.UUID, float],
    bm25: dict[uuid.UUID, float],
    rerank: dict[uuid.UUID, float],
    limit: int,
) -> list[SearchHit]:
    hits: list[SearchHit] = []
    for chunk_id, score in sorted(scores.items(), key=lambda item: item[1], reverse=True)[:limit]:
        pair = chunks.get(chunk_id)
        if pair is None:
            continue
        chunk, document = pair
        hits.append(
            SearchHit(
                chunk_id=chunk.id,
                document_id=document.id,
                document_title=document.title,
                version_id=chunk.version_id,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                section=chunk.section,
                text=chunk.text,
                score=score,
                dense_score=dense.get(chunk_id),
                bm25_score=bm25.get(chunk_id),
                rerank_score=rerank.get(chunk_id),
            )
        )
    return hits


async def hybrid_search(
    session: AsyncSession,
    principal: Principal,
    workspace_id: uuid.UUID,
    payload: SearchRequest,
) -> SearchResponse:
    settings = get_settings()
    async with tenant_transaction(session, principal.org_id):
        workspace = await session.get(Workspace, workspace_id)
        if workspace is None or workspace.deleted_at is not None:
            raise AppError(status_code=404, title="Workspace not found", code="not_found")
    timings: dict[str, float] = {}
    started_total = time.perf_counter()

    started = time.perf_counter()
    rewritten = await _rewrite_query(payload.query, settings)
    timings["rewrite"] = round((time.perf_counter() - started) * 1000, 1)

    dense_matches: list[VectorMatch] = []
    started = time.perf_counter()
    try:
        embedder = get_embedder(settings)
        vectors = await embedder.embed([rewritten], task_type="RETRIEVAL_QUERY")
        if vectors:
            dense_matches = await get_vector_store(settings).query(
                namespace=namespace_for_org(principal.org_id),
                vector=vectors[0],
                top_k=settings.rag_dense_top_k,
                metadata_filter=_metadata_filter(workspace_id, payload.filters),
            )
    except Exception as exc:
        logger.warning("dense_search_failed", error=str(exc)[:200])
    timings["dense"] = round((time.perf_counter() - started) * 1000, 1)

    started = time.perf_counter()
    bm25_rows = await _bm25_search(
        session,
        org_id=principal.org_id,
        workspace_id=workspace_id,
        query=rewritten,
        filters=payload.filters,
        limit=settings.rag_bm25_top_k,
    )
    timings["bm25"] = round((time.perf_counter() - started) * 1000, 1)

    dense_ids, dense_scores = await _resolve_dense(session, principal.org_id, dense_matches)
    bm25_map = dict(bm25_rows)
    fused = reciprocal_rank_fusion(
        dense_ids, [chunk_id for chunk_id, _ in bm25_rows], k=settings.rag_rrf_k
    )

    candidate_ids = [
        chunk_id
        for chunk_id, _ in sorted(fused.items(), key=lambda item: item[1], reverse=True)[
            : settings.rag_rerank_candidates
        ]
    ]
    chunks = await _load_chunks(session, principal.org_id, candidate_ids)

    started = time.perf_counter()
    reranked = False
    rerank_scores: dict[uuid.UUID, float] = {}
    reranker = get_reranker(settings)
    if reranker and chunks:
        ordered_ids = [chunk_id for chunk_id in candidate_ids if chunk_id in chunks]
        try:
            ranked = await reranker.rerank(
                query=payload.query,
                documents=[chunks[chunk_id][0].text for chunk_id in ordered_ids],
                top_n=settings.rag_final_top_k,
            )
            for hit in ranked:
                if 0 <= hit.index < len(ordered_ids):
                    rerank_scores[ordered_ids[hit.index]] = hit.score
            reranked = bool(ranked)
        except Exception as exc:
            logger.warning("rerank_failed", error=str(exc)[:200])
    timings["rerank"] = round((time.perf_counter() - started) * 1000, 1)

    final_scores = rerank_scores if reranked else fused
    final_limit = payload.top_k or settings.rag_final_top_k
    results = _build_hits(
        scores=final_scores,
        chunks=chunks,
        dense=dense_scores,
        bm25=bm25_map,
        rerank=rerank_scores,
        limit=final_limit,
    )
    timings["total"] = round((time.perf_counter() - started_total) * 1000, 1)

    try:
        async with tenant_transaction(session, principal.org_id):
            session.add(
                RetrievalEvent(
                    org_id=principal.org_id,
                    workspace_id=workspace_id,
                    user_id=principal.user_id,
                    query=payload.query[:1000],
                    rewritten_query=rewritten[:1000],
                    dense_hits=len(dense_ids),
                    bm25_hits=len(bm25_rows),
                    result_count=len(results),
                    reranked=reranked,
                    latency_ms=int(timings["total"]),
                    top_chunk_ids=[hit.chunk_id for hit in results[:5]],
                )
            )
    except Exception:
        logger.warning("retrieval_event_failed", exc_info=True)

    await record_usage_safe(
        session,
        org_id=principal.org_id,
        user_id=principal.user_id,
        kind=UsageKind.QUERIES,
        qty=1,
        meta={"source": "search"},
    )
    if rewritten:
        await record_usage_safe(
            session,
            org_id=principal.org_id,
            user_id=principal.user_id,
            kind=UsageKind.EMBEDDING_TOKENS,
            qty=estimate_tokens(rewritten),
            meta={"source": "search_query"},
        )
    if reranked:
        await record_usage_safe(
            session,
            org_id=principal.org_id,
            user_id=principal.user_id,
            kind=UsageKind.RERANK_CALLS,
            qty=max(1, len(rerank_scores)),
            meta={"source": "search"},
        )

    answer_payload: dict[str, Any] = {
        "answer": None,
        "answer_mode": None,
        "answer_verified": None,
        "grounding": None,
        "answer_citations": [],
    }
    if payload.include_answer:
        started_answer = time.perf_counter()
        try:
            generated = await _generate_search_answer(payload.query, results, settings)
            answer_payload = {
                "answer": generated["answer"],
                "answer_mode": generated["answer_mode"],
                "answer_verified": generated["answer_verified"],
                "grounding": generated["grounding"],
                "answer_citations": generated["answer_citations"],
            }
            if generated.get("answer_mode") == "llm":
                await record_usage_safe(
                    session,
                    org_id=principal.org_id,
                    user_id=principal.user_id,
                    kind=UsageKind.LLM_TOKENS,
                    qty=int(generated.get("tokens") or 0),
                    meta={"source": "search_answer"},
                )
        except Exception:
            logger.warning("search_answer_failed", exc_info=True)
        timings["answer"] = round((time.perf_counter() - started_answer) * 1000, 1)

    logger.info(
        "hybrid_search",
        workspace_id=str(workspace_id),
        dense=len(dense_ids),
        bm25=len(bm25_rows),
        results=len(results),
        reranked=reranked,
    )
    return SearchResponse(
        query=payload.query,
        rewritten_query=rewritten,
        results=results,
        dense_hits=len(dense_ids),
        bm25_hits=len(bm25_rows),
        reranked=reranked,
        timings_ms=timings,
        **answer_payload,
    )


async def list_search_history(
    session: AsyncSession,
    principal: Principal,
    workspace_id: uuid.UUID,
    limit: int = 20,
) -> list[RetrievalEvent]:
    """Most recent searches run inside one project (workspace)."""
    async with tenant_transaction(session, principal.org_id):
        workspace = await session.get(Workspace, workspace_id)
        if workspace is None or workspace.deleted_at is not None:
            raise AppError(status_code=404, title="Project not found", code="not_found")
        rows = await session.scalars(
            select(RetrievalEvent)
            .where(
                RetrievalEvent.org_id == principal.org_id,
                RetrievalEvent.workspace_id == workspace_id,
            )
            .order_by(RetrievalEvent.created_at.desc())
            .limit(max(1, min(limit, 50)))
        )
        return list(rows.all())
