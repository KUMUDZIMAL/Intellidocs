"""S3 / MinIO object storage helpers (presigned PUT/GET, head, delete)."""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
import uuid
from functools import lru_cache
from pathlib import Path, PurePosixPath

import boto3
import httpx
import structlog
from botocore.client import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings, get_settings
from app.core.errors import AppError

logger = structlog.get_logger(__name__)

_SAFE = re.compile(r"[^A-Za-z0-9._-]+")


class StorageError(AppError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            status_code=502, title="Storage error", detail=detail, code="storage_error"
        )


@lru_cache
def _client():  # type: ignore[no-untyped-def]
    settings = get_settings()
    addressing_style = "path" if settings.s3_force_path_style else "auto"
    return boto3.client(
        "s3",
        region_name=settings.aws_region,
        endpoint_url=settings.s3_endpoint_url,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": addressing_style},
            retries={"max_attempts": 3, "mode": "standard"},
        ),
    )


@lru_cache
def _public_client():  # type: ignore[no-untyped-def]
    settings = get_settings()
    endpoint = settings.s3_public_endpoint_url or settings.s3_endpoint_url
    addressing_style = "path" if settings.s3_force_path_style else "auto"
    return boto3.client(
        "s3",
        region_name=settings.aws_region,
        endpoint_url=endpoint,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": addressing_style},
            retries={"max_attempts": 2, "mode": "standard"},
        ),
    )


def safe_filename(filename: str) -> str:
    name = PurePosixPath(filename).name
    cleaned = _SAFE.sub("-", name).strip(".-") or "document.pdf"
    return cleaned[:180]


def build_report_key(*, org_id: uuid.UUID, report_id: uuid.UUID) -> str:
    return f"orgs/{org_id}/reports/{report_id}.pdf"


def build_object_key(
    *, org_id: uuid.UUID, workspace_id: uuid.UUID, document_id: uuid.UUID, filename: str
) -> str:
    return (
        f"orgs/{org_id}/workspaces/{workspace_id}/documents/{document_id}/"
        f"{uuid.uuid4().hex}-{safe_filename(filename)}"
    )


def ensure_bucket(settings: Settings | None = None) -> None:
    """Create the dev bucket if missing. No-op in production (infra-owned)."""
    settings = settings or get_settings()
    if settings.is_production:
        return
    client = _client()
    try:
        client.head_bucket(Bucket=settings.s3_bucket)
    except ClientError:
        try:
            client.create_bucket(Bucket=settings.s3_bucket)
            logger.info("s3_bucket_created", bucket=settings.s3_bucket)
        except (BotoCoreError, ClientError) as exc:
            logger.warning("s3_bucket_create_failed", error=str(exc))


async def presign_put(
    *, key: str, content_type: str, ttl: int | None = None, settings: Settings | None = None
) -> str:
    settings = settings or get_settings()
    client = _public_client()
    try:
        return await asyncio.to_thread(
            client.generate_presigned_url,
            "put_object",
            Params={"Bucket": settings.s3_bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=ttl or settings.s3_presign_ttl,
        )
    except (BotoCoreError, ClientError) as exc:
        raise StorageError("Could not create upload URL") from exc


async def presign_get(*, key: str, ttl: int = 300, settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    client = _public_client()
    try:
        return await asyncio.to_thread(
            client.generate_presigned_url,
            "get_object",
            Params={"Bucket": settings.s3_bucket, "Key": key},
            ExpiresIn=ttl,
        )
    except (BotoCoreError, ClientError) as exc:
        raise StorageError("Could not create download URL") from exc


async def head_object(key: str, settings: Settings | None = None) -> int | None:
    """Return object size in bytes, or ``None`` if it does not exist."""
    settings = settings or get_settings()
    client = _client()
    try:
        response = await asyncio.to_thread(client.head_object, Bucket=settings.s3_bucket, Key=key)
        return int(response["ContentLength"])
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code in {"404", "NoSuchKey", "NotFound"}:
            return None
        raise StorageError("Could not verify the uploaded file") from exc
    except BotoCoreError as exc:
        raise StorageError("Could not verify the uploaded file") from exc


async def delete_object(key: str, settings: Settings | None = None) -> None:
    settings = settings or get_settings()
    client = _client()
    try:
        await asyncio.to_thread(client.delete_object, Bucket=settings.s3_bucket, Key=key)
    except (BotoCoreError, ClientError) as exc:
        logger.warning("s3_delete_failed", key=key, error=str(exc))


async def download_to_temp(key: str, settings: Settings | None = None) -> Path:
    """Download an object to a temporary local file and return its path."""
    settings = settings or get_settings()
    client = _client()
    suffix = Path(key).suffix or ".pdf"
    handle, path = tempfile.mkstemp(prefix="intellidocs-", suffix=suffix)
    os.close(handle)
    destination = Path(path)
    try:
        await asyncio.to_thread(client.download_file, settings.s3_bucket, key, str(destination))
    except (BotoCoreError, ClientError) as exc:
        destination.unlink(missing_ok=True)
        raise StorageError("Could not download the document") from exc
    return destination


async def upload_bytes(
    *,
    key: str,
    data: bytes,
    content_type: str = "application/pdf",
    settings: Settings | None = None,
) -> None:
    """Upload bytes with a short-lived presigned PUT (works with S3 and S3Mock)."""
    settings = settings or get_settings()
    client = _client()
    try:
        url = await asyncio.to_thread(
            client.generate_presigned_url,
            "put_object",
            Params={"Bucket": settings.s3_bucket, "Key": key, "ContentType": content_type},
            ExpiresIn=120,
        )
    except (BotoCoreError, ClientError) as exc:
        raise StorageError("Could not create the upload URL") from exc
    try:
        async with httpx.AsyncClient(timeout=60) as http:
            response = await http.put(url, content=data, headers={"Content-Type": content_type})
    except httpx.HTTPError as exc:
        raise StorageError("Could not store the generated report") from exc
    if response.status_code not in {200, 201}:
        raise StorageError(f"Could not store the generated report ({response.status_code})")
