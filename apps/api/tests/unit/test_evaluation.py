"""Unit tests for the RAG evaluation metrics."""

from __future__ import annotations

from app.services.evaluation import EvalHit, GoldenQuestion, evaluate, evaluate_question


def _hit(title: str, page: int, text: str) -> EvalHit:
    return EvalHit(document_title=title, page_start=page, page_end=page, text=text)


def test_relevant_hit_at_rank_two() -> None:
    question = GoldenQuestion(
        id="q1",
        query="revenue",
        expected_title_contains=["Financials"],
        expected_pages=[1],
        must_contain_terms=["Revenue"],
    )
    hits = [
        _hit("Other", 1, "unrelated"),
        _hit("Financials 2025", 1, "Revenue increased"),
    ]

    score = evaluate_question(question, hits, k=5)

    assert score.matched_rank == 2
    assert score.recall == 1.0
    assert score.reciprocal_rank == 0.5
    assert score.page_valid == 1.0
    assert score.term_coverage == 1.0


def test_wrong_page_is_not_relevant() -> None:
    question = GoldenQuestion(
        id="q2", query="payables", expected_title_contains=["Financials"], expected_pages=[2]
    )

    score = evaluate_question(question, [_hit("Financials", 1, "payables")], k=5)

    assert score.matched_rank is None
    assert score.recall == 0.0
    assert score.page_valid == 0.0


def test_aggregate_and_gate() -> None:
    questions = [
        GoldenQuestion(id="a", query="a", expected_title_contains=["Doc"], expected_pages=[1]),
        GoldenQuestion(id="b", query="b", expected_title_contains=["Doc"], expected_pages=[2]),
    ]

    def retrieve(query: str) -> list[EvalHit]:
        if query == "a":
            return [_hit("Doc", 1, "alpha")]
        return [_hit("Doc", 3, "beta")]

    report = evaluate(questions, retrieve, k=5)

    assert report.recall_at_k == 0.5
    assert report.mrr == 0.5
    assert report.passed is False

    report.thresholds["recall_at_k"] = 0.5
    assert report.as_dict()["questions"] == 2
