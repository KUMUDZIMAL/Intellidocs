"""Run the retrieval eval harness against an organization workspace.

Example:
    python -m scripts.eval_rag --org-id <uuid> --workspace-id <uuid>
    python -m scripts.eval_rag --org-id <uuid> --workspace-id <uuid> --no-gate

Exits non-zero when metrics fall below thresholds (unless ``--no-gate``).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import uuid
from pathlib import Path

from app.auth.deps import Principal
from app.db.enums import OrgRole
from app.db.session import dispose_engine, get_session_factory
from app.schemas.search import SearchRequest
from app.services.evaluation import EvalHit, evaluate, load_golden
from app.services.search import hybrid_search

DEFAULT_FIXTURES = (
    Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "golden_retrieval.json"
)


async def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate hybrid retrieval quality")
    parser.add_argument("--org-id", required=True, type=uuid.UUID)
    parser.add_argument("--workspace-id", required=True, type=uuid.UUID)
    parser.add_argument("--fixtures", type=Path, default=DEFAULT_FIXTURES)
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--no-gate", action="store_true", help="Always exit 0")
    args = parser.parse_args()

    questions = load_golden(args.fixtures)
    principal = Principal(
        user_id=uuid.uuid4(),
        org_id=args.org_id,
        role=OrgRole.OWNER.value,
        session_id="eval-harness",
        via_cookie=False,
    )
    factory = get_session_factory()
    prefetched: dict[str, list[EvalHit]] = {}

    async with factory() as session:
        for question in questions:
            response = await hybrid_search(
                session,
                principal,
                args.workspace_id,
                SearchRequest(query=question.query, top_k=args.k),
            )
            prefetched[question.query] = [
                EvalHit(
                    document_title=hit.document_title,
                    page_start=hit.page_start,
                    page_end=hit.page_end,
                    text=hit.text,
                    score=hit.score,
                )
                for hit in response.results
            ]

    report = evaluate(questions, lambda query: prefetched.get(query, []), k=args.k)
    payload = report.as_dict()
    print(json.dumps(payload, indent=2))

    await dispose_engine()
    if report.passed or args.no_gate:
        return 0
    print("Eval gate failed: metrics below thresholds")
    return 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
