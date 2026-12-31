"""Structured extraction and multi-document comparison (LLM + validation)."""

from __future__ import annotations

import json
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import jsonschema
import structlog
from jsonschema import Draft202012Validator, SchemaError, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.verification import quote_supported
from app.auth.audit import record_audit
from app.auth.deps import Principal
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.enums import JobStatus, UsageKind
from app.db.models.chunk import Chunk
from app.db.models.document import Document, DocumentVersion
from app.db.models.intelligence import Comparison, Extraction
from app.db.session import get_session_factory
from app.db.tenant import tenant_transaction
from app.schemas.intelligence import ComparisonCreate, ExtractionCreate
from app.services.llm import generate_json
from app.services.parsing import estimate_tokens
from app.services.queue import enqueue_comparison, enqueue_extraction
from app.services.usage import record_usage_safe

logger = structlog.get_logger(__name__)

Answerer = Callable[[str, str | None], Awaitable[dict[str, object] | None]]
_PROPERTY_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_ -]{0,63}$")
_ALLOWED_TYPES = {"string", "number", "integer", "boolean", "array", "object"}


def validate_extraction_schema(schema: dict[str, object]) -> None:
    """Reject malformed or overly permissive schemas with a 422."""
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise AppError(
            status_code=422,
            title="Invalid schema",
            detail='Schema must be an object with type "object" and a properties map',
            code="invalid_schema",
        )
    properties = schema.get("properties")
    if not isinstance(properties, dict) or not properties:
        raise AppError(
            status_code=422,
            title="Invalid schema",
            detail="Schema must declare at least one property",
            code="invalid_schema",
        )
    if len(properties) > 50:
        raise AppError(
            status_code=422,
            title="Invalid schema",
            detail="Maximum 50 properties per extraction",
            code="invalid_schema",
        )
    for name, definition in properties.items():
        if not isinstance(name, str) or not _PROPERTY_NAME.match(name):
            raise AppError(
                status_code=422,
                title="Invalid schema",
                detail=f"Unsupported property name: {name!r}",
                code="invalid_schema",
            )
        if not isinstance(definition, dict) or definition.get("type") not in _ALLOWED_TYPES:
            raise AppError(
                status_code=422,
                title="Invalid schema",
                detail=f"Property {name!r} needs a supported type",
                code="invalid_schema",
            )
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as exc:
        raise AppError(
            status_code=422,
            title="Invalid schema",
            detail=str(exc)[:200],
            code="invalid_schema",
        ) from exc


async def _default_answerer(prompt: str, feedback: str | None) -> dict[str, object] | None:
    settings = get_settings()
    full_prompt = prompt + (f"\n\nCorrection: {feedback}" if feedback else "")
    return await generate_json(prompt=full_prompt, settings=settings)


def build_context(chunks: list[Chunk], budget: int) -> tuple[str, bool]:
    parts: list[str] = []
    used = 0
    for chunk in chunks:
        piece = f"[p.{chunk.page_start}] {chunk.text}"
        remaining = budget - used
        if remaining <= 0:
            return "\n\n".join(parts), True
        if len(piece) > remaining:
            parts.append(piece[:remaining])
            return "\n\n".join(parts), True
        parts.append(piece)
        used += len(piece)
    return "\n\n".join(parts), False


async def _fetch_document(
    session: AsyncSession, document_id: uuid.UUID
) -> tuple[Document | None, list[Chunk]]:
    document = await session.get(Document, document_id)
    if document is None or document.deleted_at is not None:
        return None, []
    if document.current_version_id is None:
        return document, []
    version = await session.get(DocumentVersion, document.current_version_id)
    if version is None:
        return document, []
    chunks = list(
        (
            await session.scalars(
                select(Chunk).where(Chunk.version_id == version.id).order_by(Chunk.chunk_index)
            )
        ).all()
    )
    return document, chunks


def _extract_prompt(schema: dict[str, object], title: str, context: str) -> str:
    return (
        "You extract structured data from one document. Return ONLY JSON that matches the "
        "JSON Schema below. Use null for fields that are not present; never invent values.\n"
        f"JSON Schema:\n{json.dumps(schema)}\n\n"
        f"Document: {title}\n\nText:\n{context}"
    )


async def _answer_with_retry(
    answerer: Answerer,
    prompt: str,
    validate: Callable[[dict[str, object]], None],
) -> tuple[dict[str, object] | None, str | None]:
    error: str | None = None
    for attempt in range(2):
        try:
            result = await answerer(prompt, None if attempt == 0 else error)
        except Exception as exc:
            result = None
            error = str(exc)[:500]
        if result is None:
            error = error or "No structured output (is GEMINI_API_KEY configured?)"
            continue
        try:
            validate(result)
            return result, None
        except (ValidationError, ValueError) as exc:
            error = f"Validation failed: {exc}"[:500]
            logger.info("intelligence_validation_retry", attempt=attempt, error=error)
    return None, error


async def run_extraction(
    org_id: uuid.UUID, extraction_id: uuid.UUID, *, answerer: Answerer | None = None
) -> None:
    settings = get_settings()
    answerer = answerer or _default_answerer
    factory = get_session_factory()

    async with factory() as session, tenant_transaction(session, org_id):
        extraction = await session.get(Extraction, extraction_id)
        if extraction is None:
            logger.info("extraction_missing", extraction_id=str(extraction_id))
            return
        extraction.status = JobStatus.RUNNING.value
        extraction.error = None
        document_ids = list(extraction.document_ids)
        schema = dict(extraction.schema)
        name = extraction.name

    items: list[dict[str, object]] = []
    errors: list[str] = []
    token_total = 0

    async with factory() as session:
        for document_id in document_ids:
            async with tenant_transaction(session, org_id):
                document, chunks = await _fetch_document(session, document_id)
            if document is None:
                items.append(
                    {
                        "document_id": str(document_id),
                        "document_title": "(missing)",
                        "data": None,
                        "error": "Document not found",
                        "truncated": False,
                    }
                )
                errors.append(f"Document {document_id} not found")
                continue
            if not chunks:
                items.append(
                    {
                        "document_id": str(document_id),
                        "document_title": document.title,
                        "data": None,
                        "error": "No extracted text yet",
                        "truncated": False,
                    }
                )
                errors.append(f"{document.title}: no extracted text")
                continue

            context, truncated = build_context(chunks, settings.extract_max_document_chars)
            prompt = _extract_prompt(schema, document.title, context)
            token_total += estimate_tokens(prompt)

            def validate(candidate: dict[str, object], _schema: dict[str, object] = schema) -> None:
                jsonschema.validate(instance=candidate, schema=_schema)

            data, error = await _answer_with_retry(answerer, prompt, validate)
            if isinstance(data, dict):
                token_total += estimate_tokens(json.dumps(data, default=str))
            items.append(
                {
                    "document_id": str(document.id),
                    "document_title": document.title,
                    "data": data,
                    "error": error,
                    "truncated": truncated,
                }
            )
            if error:
                errors.append(f"{document.title}: {error}")

        succeeded = any(item["data"] is not None for item in items)
        status = JobStatus.SUCCEEDED.value if succeeded else JobStatus.FAILED.value
        async with tenant_transaction(session, org_id):
            extraction = await session.get(Extraction, extraction_id)
            if extraction is None:
                return
            extraction.result = {"name": name, "documents": items}
            extraction.status = status
            extraction.error = "; ".join(errors)[:2000] if errors else None
            extraction.updated_at = datetime.now(UTC)
            await record_audit(
                session,
                org_id=org_id,
                actor_id=None,
                action="extraction.completed",
                target_type="extraction",
                target_id=str(extraction_id),
                meta={"status": status, "documents": len(items)},
            )

    async with factory() as usage_session:
        await record_usage_safe(
            usage_session,
            org_id=org_id,
            user_id=None,
            kind=UsageKind.LLM_TOKENS,
            qty=token_total,
            meta={"kind": "extraction", "extraction_id": str(extraction_id)},
        )

    logger.info(
        "extraction_complete",
        extraction_id=str(extraction_id),
        status=status,
        documents=len(items),
    )


@dataclass(slots=True)
class _PreparedDocument:
    document: Document
    chunks: list[Chunk]
    context: str
    truncated: bool


def _comparison_prompt(documents: list[_PreparedDocument], aspects: list[str]) -> str:
    sources = "\n\n".join(
        f"[D{index}] {prepared.document.title}\n{prepared.context}"
        for index, prepared in enumerate(documents, start=1)
    )
    aspect_line = ", ".join(aspects) if aspects else "(choose the most relevant aspects)"
    return (
        "Compare the documents below. For every aspect and every document:\n"
        "- Search the FULL text of the document before concluding anything is missing. For "
        "Risks, look for borrowings, loans, statutory dues, litigation, contingencies, "
        "going-concern notes and similar disclosures.\n"
        "- Provide a short value and a verbatim quote copied from that document for every "
        "fact you report.\n"
        "- Only if the document truly says nothing about the aspect, provide value "
        "'Not mentioned' and an empty quote. Never invent a quote.\n"
        'Return JSON: {"summary": string, "rows": [{"aspect": string, "values": '
        '[{"source": integer, "value": string, "quote": string}]}]}\n\n'
        f"Aspects: {aspect_line}\n\n"
        f"Documents:\n{sources}"
    )


def _validate_comparison_shape(result: dict[str, object]) -> None:
    if not isinstance(result.get("summary"), str):
        raise ValueError("summary must be a string")
    rows = result.get("rows")
    if not isinstance(rows, list):
        raise ValueError("rows must be a list")
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("aspect"), str):
            raise ValueError("each row needs an aspect")
        values = row.get("values")
        if not isinstance(values, list):
            raise ValueError("each row needs a values list")
        for value in values:
            if not isinstance(value, dict) or "source" not in value:
                raise ValueError("each value needs a source")


def _verify_comparison(
    result: dict[str, object], documents: list[_PreparedDocument]
) -> dict[str, object]:
    summary = str(result.get("summary") or "")
    rows_out: list[dict[str, object]] = []
    raw_rows = result.get("rows")
    if not isinstance(raw_rows, list):
        raw_rows = []
    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        values_out: list[dict[str, object]] = []
        for value in row.get("values") or []:
            if not isinstance(value, dict):
                continue
            try:
                source = int(value.get("source", 0))
            except (TypeError, ValueError):
                continue
            if not 1 <= source <= len(documents):
                continue
            prepared = documents[source - 1]
            quote = str(value.get("quote") or "").strip()
            page: int | None = None
            verified = False
            if quote:
                for chunk in prepared.chunks:
                    if quote_supported(quote, chunk.text):
                        verified = True
                        page = chunk.page_start
                        break
            values_out.append(
                {
                    "document_id": str(prepared.document.id),
                    "document_title": prepared.document.title,
                    "value": str(value.get("value") or "").strip(),
                    "quote": quote,
                    "page": page,
                    "verified": verified,
                }
            )
        rows_out.append({"aspect": str(row.get("aspect") or "").strip(), "values": values_out})
    return {"summary": summary, "rows": rows_out}


async def run_comparison(
    org_id: uuid.UUID, comparison_id: uuid.UUID, *, answerer: Answerer | None = None
) -> None:
    settings = get_settings()
    answerer = answerer or _default_answerer
    factory = get_session_factory()

    async with factory() as session, tenant_transaction(session, org_id):
        comparison = await session.get(Comparison, comparison_id)
        if comparison is None:
            logger.info("comparison_missing", comparison_id=str(comparison_id))
            return
        comparison.status = JobStatus.RUNNING.value
        comparison.error = None
        document_ids = list(comparison.document_ids)
        aspects = list(comparison.aspects or [])

    prepared: list[_PreparedDocument] = []
    async with factory() as session:
        for document_id in document_ids:
            async with tenant_transaction(session, org_id):
                document, chunks = await _fetch_document(session, document_id)
            if document is None or not chunks:
                continue
            context, truncated = build_context(chunks, settings.compare_max_document_chars)
            prepared.append(
                _PreparedDocument(
                    document=document, chunks=chunks, context=context, truncated=truncated
                )
            )

    result_payload: dict[str, object] | None = None
    error: str | None = None
    token_total = 0
    if len(prepared) < 2:
        error = "At least two documents with extracted text are required"
    else:
        prompt = _comparison_prompt(prepared, aspects)
        token_total += estimate_tokens(prompt)
        raw, error = await _answer_with_retry(answerer, prompt, _validate_comparison_shape)
        if raw is not None:
            token_total += estimate_tokens(json.dumps(raw, default=str))
            result_payload = _verify_comparison(raw, prepared)

    status = JobStatus.SUCCEEDED.value if result_payload is not None else JobStatus.FAILED.value
    async with factory() as session, tenant_transaction(session, org_id):
        comparison = await session.get(Comparison, comparison_id)
        if comparison is None:
            return
        comparison.result = result_payload
        comparison.status = status
        comparison.error = error[:2000] if error else None
        comparison.updated_at = datetime.now(UTC)
        await record_audit(
            session,
            org_id=org_id,
            actor_id=None,
            action="comparison.completed",
            target_type="comparison",
            target_id=str(comparison_id),
            meta={"status": status, "documents": len(prepared)},
        )

    async with factory() as usage_session:
        await record_usage_safe(
            usage_session,
            org_id=org_id,
            user_id=None,
            kind=UsageKind.LLM_TOKENS,
            qty=token_total,
            meta={"kind": "comparison", "comparison_id": str(comparison_id)},
        )

    logger.info(
        "comparison_complete",
        comparison_id=str(comparison_id),
        status=status,
        documents=len(prepared),
    )


def _serialise_cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str | int | float | bool):
        return str(value)
    return json.dumps(value, ensure_ascii=False)


_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_export_cell(value: str) -> str:
    """Neutralise spreadsheet formula injection in CSV/XLSX cells."""
    if value and value[0] in _FORMULA_PREFIXES:
        return "\x27" + value
    return value


def extraction_table(result: dict[str, object] | None) -> tuple[list[str], list[list[str]]]:
    """Flatten extraction results into (headers, rows) for CSV/XLSX export."""
    documents = (result or {}).get("documents")
    if not isinstance(documents, list) or not documents:
        return ["document_title"], []
    columns: list[str] = []
    for item in documents:
        data = item.get("data") if isinstance(item, dict) else None
        if isinstance(data, dict):
            for key in data:
                if key not in columns:
                    columns.append(str(key))
    columns.sort()
    headers = ["document_title", *columns, "error"]
    rows: list[list[str]] = []
    for item in documents:
        if not isinstance(item, dict):
            continue
        data = item.get("data") if isinstance(item.get("data"), dict) else {}
        row = [sanitize_export_cell(str(item.get("document_title") or ""))]
        for column in columns:
            row.append(sanitize_export_cell(_serialise_cell((data or {}).get(column))))
        row.append(sanitize_export_cell(str(item.get("error") or "")))
        rows.append(row)
    return headers, rows


async def create_extraction(
    session: AsyncSession,
    principal: Principal,
    payload: ExtractionCreate,
    workspace_id: uuid.UUID,
) -> Extraction:
    validate_extraction_schema(payload.schema_)
    async with tenant_transaction(session, principal.org_id):
        from app.db.models.workspace import Workspace

        workspace = await session.get(Workspace, workspace_id)
        if workspace is None or workspace.deleted_at is not None:
            raise AppError(status_code=404, title="Workspace not found", code="not_found")
        extraction = Extraction(
            org_id=principal.org_id,
            workspace_id=workspace.id,
            created_by=principal.user_id,
            name=payload.name.strip(),
            document_ids=payload.document_ids,
            schema=payload.schema_,
            status=JobStatus.QUEUED.value,
        )
        session.add(extraction)
        await session.flush()
        await record_audit(
            session,
            org_id=principal.org_id,
            actor_id=principal.user_id,
            action="extraction.created",
            target_type="extraction",
            target_id=str(extraction.id),
        )
        extraction_id = extraction.id
    try:
        enqueue_extraction(extraction_id=extraction_id, org_id=principal.org_id)
    except Exception:
        logger.warning("extraction_enqueue_failed", extraction_id=str(extraction_id))
    return extraction


async def create_comparison(
    session: AsyncSession,
    principal: Principal,
    payload: ComparisonCreate,
    workspace_id: uuid.UUID,
) -> Comparison:
    async with tenant_transaction(session, principal.org_id):
        from app.db.models.workspace import Workspace

        workspace = await session.get(Workspace, workspace_id)
        if workspace is None or workspace.deleted_at is not None:
            raise AppError(status_code=404, title="Workspace not found", code="not_found")
        comparison = Comparison(
            org_id=principal.org_id,
            workspace_id=workspace.id,
            created_by=principal.user_id,
            document_ids=payload.document_ids,
            aspects=[aspect.strip()[:80] for aspect in payload.aspects if aspect.strip()],
            status=JobStatus.QUEUED.value,
        )
        session.add(comparison)
        await session.flush()
        await record_audit(
            session,
            org_id=principal.org_id,
            actor_id=principal.user_id,
            action="comparison.created",
            target_type="comparison",
            target_id=str(comparison.id),
        )
        comparison_id = comparison.id
    try:
        enqueue_comparison(comparison_id=comparison_id, org_id=principal.org_id)
    except Exception:
        logger.warning("comparison_enqueue_failed", comparison_id=str(comparison_id))
    return comparison


async def list_extractions(
    session: AsyncSession, principal: Principal, workspace_id: uuid.UUID | None = None
) -> list[Extraction]:
    async with tenant_transaction(session, principal.org_id):
        statement = select(Extraction).where(Extraction.org_id == principal.org_id)
        if workspace_id is not None:
            statement = statement.where(Extraction.workspace_id == workspace_id)
        return list(
            (
                await session.scalars(statement.order_by(Extraction.created_at.desc()).limit(50))
            ).all()
        )


async def get_extraction(
    session: AsyncSession, principal: Principal, extraction_id: uuid.UUID
) -> Extraction:
    async with tenant_transaction(session, principal.org_id):
        extraction = await session.get(Extraction, extraction_id)
    if extraction is None:
        raise AppError(status_code=404, title="Extraction not found", code="not_found")
    return extraction


async def list_comparisons(
    session: AsyncSession, principal: Principal, workspace_id: uuid.UUID | None = None
) -> list[Comparison]:
    async with tenant_transaction(session, principal.org_id):
        statement = select(Comparison).where(Comparison.org_id == principal.org_id)
        if workspace_id is not None:
            statement = statement.where(Comparison.workspace_id == workspace_id)
        return list(
            (
                await session.scalars(statement.order_by(Comparison.created_at.desc()).limit(50))
            ).all()
        )


async def get_comparison(
    session: AsyncSession, principal: Principal, comparison_id: uuid.UUID
) -> Comparison:
    async with tenant_transaction(session, principal.org_id):
        comparison = await session.get(Comparison, comparison_id)
    if comparison is None:
        raise AppError(status_code=404, title="Comparison not found", code="not_found")
    return comparison
