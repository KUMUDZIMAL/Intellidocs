"""Pure unit tests for tenant helpers and enum SQL rendering."""

from __future__ import annotations

import uuid

import pytest
from app.db.enums import DocumentStatus, PlanTier, sql_values
from app.db.tenant import TenantContextError, require_tenant


def test_sql_values_renders_quoted_members() -> None:
    assert sql_values(PlanTier) == "'free', 'team', 'business'"
    assert "'ready'" in sql_values(DocumentStatus)


def test_require_tenant_rejects_missing_context() -> None:
    with pytest.raises(TenantContextError):
        require_tenant(None)


def test_require_tenant_returns_org_id() -> None:
    org_id = uuid.uuid4()
    assert require_tenant(org_id) is org_id
