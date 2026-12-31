"""Response models shared across the API."""

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    """Liveness payload returned by GET /health."""

    status: str = Field(examples=["ok"])
    version: str
    env: str
    dependencies: dict[str, str] = Field(
        default_factory=dict,
        description="Per-dependency status; 'unknown' until wired in later phases.",
    )


class MetaResponse(BaseModel):
    """Versioned API metadata returned by GET /api/v1/meta."""

    name: str
    version: str
    environment: str
    api_prefix: str
