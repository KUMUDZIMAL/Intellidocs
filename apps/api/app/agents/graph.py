"""Supervisor → retrieve → answer → verify (→ repair) LangGraph."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, TypedDict

from app.agents.verification import citation_source_index, verify_citations
from langgraph.graph import END, START, StateGraph

HISTORY_LIMIT = 6
_GREETING = re.compile(
    r"^(hi|hello|hey|good (morning|afternoon|evening)|thanks|thank you)[!. ]*$",
    re.IGNORECASE,
)
INSUFFICIENT = (
    "I could not find supporting evidence for that in this workspace. "
    "Try rephrasing, or confirm the relevant documents finished indexing."
)


class ChatState(TypedDict, total=False):
    question: str
    history: list[dict[str, str]]
    retrieval_query: str
    route: str
    evidence: list[dict[str, Any]]
    answer: str
    citations: list[dict[str, Any]]
    insufficient_evidence: bool
    grounding: float
    verified: bool
    attempts: int
    mode: str


Retriever = Callable[[str, list[dict[str, str]]], Awaitable[list[dict[str, Any]]]]
Answerer = Callable[
    [str, list[dict[str, str]], list[dict[str, Any]], str | None],
    Awaitable[dict[str, Any] | None],
]


@dataclass(slots=True)
class ChatDeps:
    retrieve: Retriever
    answer: Answerer
    condense: Callable[[str, list[dict[str, str]]], Awaitable[str]]
    grounding_threshold: float
    can_repair: bool


def _sentence_split(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [part.strip() for part in parts if part.strip()]


def _extractive_answer(evidence: list[dict[str, Any]]) -> dict[str, Any]:
    citations: list[dict[str, Any]] = []
    sentences: list[str] = []
    for item in evidence[:2]:
        for sentence in _sentence_split(str(item.get("text", "")))[:2]:
            if len(sentence) < 30:
                continue
            sentences.append(sentence)
            citations.append(
                {
                    "chunk_id": item["chunk_id"],
                    "document_id": item["document_id"],
                    "document_title": item["document_title"],
                    "page_no": item["page_start"],
                    "quote": sentence,
                }
            )
            break
    if not sentences:
        return {
            "answer": INSUFFICIENT,
            "citations": [],
            "insufficient_evidence": True,
            "mode": "extractive",
        }
    return {
        "answer": " ".join(sentences),
        "citations": citations,
        "insufficient_evidence": False,
        "mode": "extractive",
    }


def _map_answer(result: dict[str, Any] | None, evidence: list[dict[str, Any]]) -> dict[str, Any]:
    if not result:
        return _extractive_answer(evidence)
    answer = str(result.get("answer") or "").strip()
    insufficient = bool(result.get("insufficient_evidence")) or not answer
    citations: list[dict[str, Any]] = []
    for citation in result.get("citations") or []:
        source = citation_source_index(citation.get("source"))
        if source is None:
            continue
        index = source - 1
        if not 0 <= index < len(evidence):
            continue
        item = evidence[index]
        quote = str(citation.get("quote") or "").strip()
        if not quote:
            continue
        citations.append(
            {
                "chunk_id": item["chunk_id"],
                "document_id": item["document_id"],
                "document_title": item["document_title"],
                "page_no": item["page_start"],
                "quote": quote,
            }
        )
    if not answer:
        return _extractive_answer(evidence)
    return {
        "answer": answer,
        "citations": citations,
        "insufficient_evidence": insufficient,
        "mode": str(result.get("mode") or "llm"),
    }


def build_graph(deps: ChatDeps, checkpointer: Any | None = None):  # type: ignore[no-untyped-def]
    async def supervisor(state: ChatState) -> dict[str, Any]:
        question = state.get("question", "").strip()
        if not question:
            return {"route": "clarify"}
        if _GREETING.match(question):
            return {"route": "chitchat"}
        return {"route": "qa"}

    async def direct(state: ChatState) -> dict[str, Any]:
        if state.get("route") == "chitchat":
            return {
                "answer": "Hi — ask me anything about the documents in this workspace.",
                "citations": [],
                "insufficient_evidence": False,
                "mode": "direct",
                "verified": True,
                "grounding": 1.0,
            }
        return {
            "answer": "What would you like to know about your documents?",
            "citations": [],
            "insufficient_evidence": True,
            "mode": "direct",
            "verified": True,
            "grounding": 0.0,
        }

    async def condense(state: ChatState) -> dict[str, Any]:
        query = await deps.condense(state.get("question", ""), state.get("history", []))
        return {"retrieval_query": query or state.get("question", "")}

    async def retrieve(state: ChatState) -> dict[str, Any]:
        query = state.get("retrieval_query") or state.get("question", "")
        evidence = await deps.retrieve(query, state.get("history", []))
        return {"evidence": evidence}

    async def answer(state: ChatState) -> dict[str, Any]:
        evidence = state.get("evidence", [])
        if not evidence:
            return {
                "answer": INSUFFICIENT,
                "citations": [],
                "insufficient_evidence": True,
                "mode": "extractive",
            }
        result = await deps.answer(
            state.get("question", ""), state.get("history", []), evidence, None
        )
        return _map_answer(result, evidence)

    async def repair(state: ChatState) -> dict[str, Any]:
        evidence = state.get("evidence", [])
        feedback = (
            "The previous citations were not verbatim in the sources. "
            "Answer again using only the provided sources and copy quotes exactly."
        )
        result = await deps.answer(
            state.get("question", ""), state.get("history", []), evidence, feedback
        )
        mapped = _map_answer(result, evidence)
        mapped["attempts"] = int(state.get("attempts", 0)) + 1
        return mapped

    async def verify(state: ChatState) -> dict[str, Any]:
        citations, score = verify_citations(state.get("citations", []), state.get("evidence", []))
        insufficient = bool(state.get("insufficient_evidence"))
        verified = insufficient or (bool(citations) and score >= deps.grounding_threshold)
        return {"citations": citations, "grounding": score, "verified": verified}

    def after_supervisor(state: ChatState) -> str:
        return "condense" if state.get("route") == "qa" else "direct"

    def after_verify(state: ChatState) -> str:
        if state.get("verified") or state.get("insufficient_evidence"):
            return "end"
        if int(state.get("attempts", 0)) < 1 and deps.can_repair:
            return "repair"
        return "end"

    builder = StateGraph(ChatState)
    builder.add_node("supervisor", supervisor)
    builder.add_node("direct", direct)
    builder.add_node("condense", condense)
    builder.add_node("retrieve", retrieve)
    builder.add_node("generate", answer)
    builder.add_node("repair", repair)
    builder.add_node("verify", verify)

    builder.add_edge(START, "supervisor")
    builder.add_conditional_edges(
        "supervisor", after_supervisor, {"condense": "condense", "direct": "direct"}
    )
    builder.add_edge("condense", "retrieve")
    builder.add_edge("retrieve", "generate")
    builder.add_edge("generate", "verify")
    builder.add_conditional_edges("verify", after_verify, {"repair": "repair", "end": END})
    builder.add_edge("repair", "verify")
    builder.add_edge("direct", END)

    return builder.compile(checkpointer=checkpointer)
