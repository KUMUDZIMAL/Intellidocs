"""Purpose-based projects, dashboard overview and project-scoped outputs."""

from __future__ import annotations

import uuid

import pytest
from app.db.models.intelligence import Comparison, Extraction
from app.db.models.report import Report
from tests.integration.test_ingest import _client, _register, _workspace

pytestmark = [pytest.mark.integration, pytest.mark.asyncio(loop_scope="session")]


async def test_project_description_update_and_dashboard(owner_session) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = session["organization"]["id"]
        base_workspace = await _workspace(client, org_id)

        created = await client.post(
            f"/api/v1/organizations/{org_id}/workspaces",
            json={
                "name": "Final Year Project",
                "description": "Literature review on retrieval-augmented generation",
            },
        )
        assert created.status_code == 201, created.text
        project = created.json()
        assert project["description"] == "Literature review on retrieval-augmented generation"
        assert project["document_count"] == 0
        assert project["conversation_count"] == 0

        listed = await client.get(f"/api/v1/organizations/{org_id}/workspaces")
        assert listed.status_code == 200
        assert any(item["id"] == base_workspace for item in listed.json())
        assert any(item["description"] for item in listed.json())

        updated = await client.patch(
            f"/api/v1/organizations/{org_id}/workspaces/{project['id']}",
            json={"name": "RAG Literature Review", "description": "Updated project scope"},
        )
        assert updated.status_code == 200, updated.text
        body = updated.json()
        assert body["name"] == "RAG Literature Review"
        assert body["description"] == "Updated project scope"

        dashboard = await client.get("/api/v1/dashboard")
        assert dashboard.status_code == 200, dashboard.text
        data = dashboard.json()
        assert data["stats"]["projects"] >= 2
        assert any(item["name"] == "RAG Literature Review" for item in data["projects"])
        assert any(item["description"] == "Updated project scope" for item in data["projects"])
        for key in (
            "recent_documents",
            "recent_conversations",
            "recent_comparisons",
            "recent_reports",
            "recent_searches",
        ):
            assert isinstance(data[key], list)


async def test_outputs_are_filtered_by_project(owner_session) -> None:  # type: ignore[no-untyped-def]
    async with _client() as client:
        session = await _register(client)
        org_id = uuid.UUID(session["organization"]["id"])
        workspace_id = uuid.UUID(await _workspace(client, org_id))
        other_workspace_id = uuid.uuid4()

        comparison = Comparison(
            org_id=org_id,
            workspace_id=workspace_id,
            document_ids=[uuid.uuid4(), uuid.uuid4()],
            aspects=["Methodology"],
            status="succeeded",
            result={"summary": "s", "rows": []},
        )
        extraction = Extraction(
            org_id=org_id,
            workspace_id=workspace_id,
            name="Research paper metadata",
            document_ids=[uuid.uuid4()],
            schema={"type": "object", "properties": {"title": {"type": "string"}}},
            status="succeeded",
            result={"documents": []},
        )
        report = Report(
            org_id=org_id,
            workspace_id=workspace_id,
            kind="comparison",
            source_id=comparison.id,
            status="succeeded",
            title="Project report",
        )
        owner_session.add_all([comparison, extraction, report])
        await owner_session.commit()

        comparisons = await client.get(f"/api/v1/comparisons?workspace_id={workspace_id}")
        assert comparisons.status_code == 200
        assert any(item["id"] == str(comparison.id) for item in comparisons.json())

        other_comparisons = await client.get(
            f"/api/v1/comparisons?workspace_id={other_workspace_id}"
        )
        assert other_comparisons.status_code == 200
        assert all(item["id"] != str(comparison.id) for item in other_comparisons.json())

        extractions = await client.get(f"/api/v1/extractions?workspace_id={workspace_id}")
        assert extractions.status_code == 200
        assert any(item["name"] == "Research paper metadata" for item in extractions.json())

        reports = await client.get(f"/api/v1/reports?workspace_id={workspace_id}")
        assert reports.status_code == 200
        assert any(item["title"] == "Project report" for item in reports.json())
        assert any(item["workspace_id"] == str(workspace_id) for item in reports.json())

        other_reports = await client.get(f"/api/v1/reports?workspace_id={other_workspace_id}")
        assert other_reports.status_code == 200
        assert all(item["title"] != "Project report" for item in other_reports.json())
