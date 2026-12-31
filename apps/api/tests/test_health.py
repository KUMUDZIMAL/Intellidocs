"""Phase 1/3 smoke tests for the API health endpoint (no live DB required)."""

from __future__ import annotations

import pytest
from app.main import app
from fastapi.testclient import TestClient

client = TestClient(app)


def _patch_probes(monkeypatch: pytest.MonkeyPatch, database: str, redis: str) -> None:
    async def fake_database(settings: object | None = None) -> str:
        return database

    async def fake_redis(settings: object | None = None) -> str:
        return redis

    monkeypatch.setattr("app.api.health.probe_database", fake_database)
    monkeypatch.setattr("app.api.health.probe_redis", fake_redis)


@pytest.mark.parametrize(
    ("database", "redis", "expected", "code"),
    [
        ("ok", "ok", "ok", 200),
        ("ok", "error", "degraded", 200),
        ("error", "ok", "error", 503),
    ],
)
def test_health_status_matrix(
    monkeypatch: pytest.MonkeyPatch, database: str, redis: str, expected: str, code: int
) -> None:
    _patch_probes(monkeypatch, database, redis)

    response = client.get("/health")

    assert response.status_code == code
    body = response.json()
    assert body["status"] == expected
    assert body["dependencies"]["database"] == database
    assert body["dependencies"]["redis"] == redis
    assert body["dependencies"]["object_storage"] == "not_configured"


def test_health_sets_request_id_header(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_probes(monkeypatch, "ok", "ok")

    response = client.get("/health")

    assert response.headers.get("X-Request-ID")


def test_health_echoes_incoming_request_id(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_probes(monkeypatch, "ok", "ok")

    response = client.get("/health", headers={"X-Request-ID": "test-correlation-id"})

    assert response.headers["X-Request-ID"] == "test-correlation-id"


def test_versioned_meta_endpoint() -> None:
    response = client.get("/api/v1/meta")

    assert response.status_code == 200
    assert response.json()["api_prefix"] == "/api/v1"


def test_unknown_route_returns_problem_json() -> None:
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["status"] == 404
