"""Minimal Gemini JSON generation for query rewriting and agent steps."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import httpx
import structlog

from app.core.config import Settings, get_settings

logger = structlog.get_logger(__name__)

GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)


class LLMError(RuntimeError):
    """Raised when the model call fails irrecoverably."""


async def generate_json(
    *,
    prompt: str,
    settings: Settings | None = None,
    model: str | None = None,
    temperature: float = 0.1,
    client: httpx.AsyncClient | None = None,
) -> dict[str, Any] | None:
    """Return parsed JSON or ``None`` when no key is configured / parsing fails."""
    settings = settings or get_settings()
    if settings.llm_provider.lower() != "gemini" or not settings.gemini_api_key:
        return None

    model_name = model or settings.llm_model_light
    url = f"{GEMINI_BASE}/models/{model_name}:generateContent"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "responseMimeType": "application/json",
        },
    }

    response_text: str | None = None
    for attempt in range(2):
        try:
            owns_client = client is None
            http = client or httpx.AsyncClient(timeout=25)
            try:
                response = await http.post(
                    url, params={"key": settings.gemini_api_key}, json=payload
                )
            finally:
                if owns_client:
                    await http.aclose()
            if response.status_code in {429, 500, 502, 503, 504}:
                raise LLMError(f"Gemini transient status {response.status_code}")
            if response.status_code != 200:
                raise LLMError(f"Gemini error {response.status_code}: {response.text[:200]}")
            candidates = response.json().get("candidates", [])
            parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
            response_text = str(parts[0].get("text", "")) if parts else None
            break
        except (httpx.HTTPError, LLMError, KeyError, IndexError) as exc:
            logger.warning("llm_generate_failed", attempt=attempt, error=str(exc))
            if attempt == 0:
                await asyncio.sleep(1.0)
            else:
                return None

    if not response_text:
        return None
    cleaned = _FENCE.sub("", response_text).strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        logger.warning("llm_invalid_json", preview=cleaned[:200])
        return None
    return parsed if isinstance(parsed, dict) else None
