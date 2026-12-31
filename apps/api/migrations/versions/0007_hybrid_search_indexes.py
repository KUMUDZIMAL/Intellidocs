"""Hybrid search indexes: ParadeDB BM25 plus a tsvector fallback.

ParadeDB's pg_search ships in the runtime image. A generated ``tsvector`` column
and GIN index provide a portable fallback if the extension is unavailable.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-11 17:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_search")
    op.execute(
        "ALTER TABLE chunks ADD COLUMN IF NOT EXISTS search_vector tsvector "
        "GENERATED ALWAYS AS (to_tsvector('english', coalesce(text, ''))) STORED"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_chunks_search_vector ON chunks USING gin (search_vector)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_chunks_bm25 ON chunks USING bm25 (id, text) "
        "WITH (key_field = 'id')"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_chunks_bm25")
    op.execute("DROP INDEX IF EXISTS ix_chunks_search_vector")
    op.execute("ALTER TABLE chunks DROP COLUMN IF EXISTS search_vector")
