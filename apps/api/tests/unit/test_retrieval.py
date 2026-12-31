"""Unit test for reciprocal rank fusion."""

from __future__ import annotations

import uuid

from app.services.search import reciprocal_rank_fusion


def test_items_in_both_lists_rank_highest() -> None:
    shared, only_dense, only_bm25 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    fused = reciprocal_rank_fusion([shared, only_dense], [shared, only_bm25], k=60)

    assert fused[shared] > fused[only_dense]
    assert fused[shared] > fused[only_bm25]
    assert fused[only_dense] == fused[only_bm25]


def test_ranks_use_one_based_positions() -> None:
    first, second = uuid.uuid4(), uuid.uuid4()

    fused = reciprocal_rank_fusion([first, second], [], k=60)

    assert fused[first] == 1 / 61
    assert fused[second] == 1 / 62
