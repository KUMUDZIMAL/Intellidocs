"""Offline RAG evaluation: recall@k, MRR, page validity and term coverage."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_THRESHOLDS = {
    "recall_at_k": 0.8,
    "mrr": 0.6,
    "page_validity": 0.9,
    "term_coverage": 0.8,
}


@dataclass(slots=True)
class GoldenQuestion:
    id: str
    query: str
    expected_title_contains: list[str] = field(default_factory=list)
    expected_pages: list[int] = field(default_factory=list)
    must_contain_terms: list[str] = field(default_factory=list)


@dataclass(slots=True)
class EvalHit:
    document_title: str
    page_start: int
    page_end: int
    text: str
    score: float = 0.0


@dataclass(slots=True)
class QuestionScore:
    question_id: str
    matched_rank: int | None
    recall: float
    reciprocal_rank: float
    page_valid: float
    term_coverage: float


@dataclass(slots=True)
class EvalReport:
    questions: list[QuestionScore]
    recall_at_k: float
    mrr: float
    page_validity: float
    term_coverage: float
    k: int
    thresholds: dict[str, float]
    passed: bool

    def as_dict(self) -> dict[str, object]:
        return {
            "k": self.k,
            "questions": len(self.questions),
            "recall_at_k": round(self.recall_at_k, 4),
            "mrr": round(self.mrr, 4),
            "page_validity": round(self.page_validity, 4),
            "term_coverage": round(self.term_coverage, 4),
            "thresholds": self.thresholds,
            "passed": self.passed,
            "per_question": [
                {
                    "id": q.question_id,
                    "matched_rank": q.matched_rank,
                    "recall": q.recall,
                    "reciprocal_rank": round(q.reciprocal_rank, 4),
                    "page_valid": q.page_valid,
                    "term_coverage": round(q.term_coverage, 4),
                }
                for q in self.questions
            ],
        }


def load_golden(path: Path) -> list[GoldenQuestion]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    questions = payload.get("questions", payload)
    return [
        GoldenQuestion(
            id=str(item["id"]),
            query=str(item["query"]),
            expected_title_contains=[
                str(value) for value in item.get("expected_title_contains", [])
            ],
            expected_pages=[int(value) for value in item.get("expected_pages", [])],
            must_contain_terms=[str(value) for value in item.get("must_contain_terms", [])],
        )
        for item in questions
    ]


def _is_relevant(question: GoldenQuestion, hit: EvalHit) -> bool:
    title = hit.document_title.lower()
    if question.expected_title_contains and not all(
        needle.lower() in title for needle in question.expected_title_contains
    ):
        return False
    return not (
        question.expected_pages
        and not any(hit.page_start <= page <= hit.page_end for page in question.expected_pages)
    )


def evaluate_question(question: GoldenQuestion, hits: list[EvalHit], k: int) -> QuestionScore:
    top = hits[:k]
    matched_rank: int | None = None
    for rank, hit in enumerate(top, start=1):
        if _is_relevant(question, hit):
            matched_rank = rank
            break

    pages = set(question.expected_pages)
    page_valid = 1.0
    if pages:
        page_valid = 1.0 if matched_rank is not None else 0.0

    combined = " ".join(hit.text.lower() for hit in top)
    if question.must_contain_terms:
        found = sum(1 for term in question.must_contain_terms if term.lower() in combined)
        term_coverage = found / len(question.must_contain_terms)
    else:
        term_coverage = 1.0 if top else 0.0

    return QuestionScore(
        question_id=question.id,
        matched_rank=matched_rank,
        recall=1.0 if matched_rank is not None else 0.0,
        reciprocal_rank=1.0 / matched_rank if matched_rank else 0.0,
        page_valid=page_valid,
        term_coverage=term_coverage,
    )


def evaluate(
    questions: list[GoldenQuestion],
    retrieve: Callable[[str], list[EvalHit]],
    *,
    k: int = 5,
    thresholds: dict[str, float] | None = None,
) -> EvalReport:
    scores = [evaluate_question(question, retrieve(question.query), k) for question in questions]
    count = max(1, len(scores))
    report = EvalReport(
        questions=scores,
        recall_at_k=sum(score.recall for score in scores) / count,
        mrr=sum(score.reciprocal_rank for score in scores) / count,
        page_validity=sum(score.page_valid for score in scores) / count,
        term_coverage=sum(score.term_coverage for score in scores) / count,
        k=k,
        thresholds=thresholds or DEFAULT_THRESHOLDS,
        passed=False,
    )
    report.passed = (
        report.recall_at_k >= report.thresholds["recall_at_k"]
        and report.mrr >= report.thresholds["mrr"]
        and report.page_validity >= report.thresholds["page_validity"]
        and report.term_coverage >= report.thresholds["term_coverage"]
    )
    return report
