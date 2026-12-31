"""Re-embed documents for one organization.

Usage:
    python -m scripts.reindex --org-id <uuid> [--inline]

Without ``--inline`` the documents are queued for the Celery ``embed`` workers.
"""

from __future__ import annotations

import argparse
import asyncio
import uuid

from app.core.config import get_settings
from app.db.models.chunk import Chunk
from app.db.models.document import Document
from app.db.session import dispose_engine, get_session_factory
from app.db.tenant import tenant_transaction
from app.services.embedding_ingest import embed_document
from app.services.queue import enqueue_embed
from sqlalchemy import select


async def _documents_with_unembedded_chunks(org_id: uuid.UUID) -> list[uuid.UUID]:
    factory = get_session_factory()
    async with factory() as session, tenant_transaction(session, org_id):
        rows = (
            await session.execute(
                select(Document.id)
                .join(Chunk, Chunk.version_id == Document.current_version_id)
                .where(
                    Document.deleted_at.is_(None),
                    Chunk.embedding_status != "embedded",
                )
                .distinct()
            )
        ).scalars()
        return list(rows)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Re-embed chunks for an organization")
    parser.add_argument("--org-id", required=True, type=uuid.UUID)
    parser.add_argument("--inline", action="store_true", help="Run in-process instead of queuing")
    args = parser.parse_args()

    org_id: uuid.UUID = args.org_id
    document_ids = await _documents_with_unembedded_chunks(org_id)
    print(f"{len(document_ids)} document(s) need embeddings for org {org_id}")

    for document_id in document_ids:
        if args.inline:
            await embed_document(document_id, org_id)
        else:
            enqueue_embed(document_id=document_id, org_id=org_id)

    await dispose_engine()
    settings = get_settings()
    print(f"Done (model={settings.embedding_model}, index={settings.pinecone_index})")


if __name__ == "__main__":
    asyncio.run(main())
