"""Central application settings loaded from the environment."""

from __future__ import annotations

import re
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROLE_NAME = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


class Settings(BaseSettings):
    """Runtime configuration. Values come from env vars and/or a local .env file."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        env_ignore_empty=True,
    )

    # --- application -------------------------------------------------------
    env: str = "development"
    app_name: str = "IntelliDocs API"
    version: str = "0.1.0"
    debug: bool = False
    api_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000,http://localhost"

    # --- infrastructure ----------------------------------------------------
    # Owner/superuser connection: migrations only.
    database_url: str = "postgresql+asyncpg://intellidocs:intellidocs@postgres:5432/intellidocs"
    # Non-superuser connection used by the API and workers so RLS is enforced.
    app_database_url: str | None = None
    app_db_user: str = "intellidocs_app"
    app_db_password: str = "intellidocs_app"
    db_pool_size: int = Field(default=10, ge=1)
    db_max_overflow: int = Field(default=20, ge=0)
    db_pool_timeout: int = Field(default=30, ge=1)
    db_echo: bool = False
    db_probe_timeout: float = Field(default=2.0, gt=0)

    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "redis://redis:6379/1"
    celery_result_backend: str = "redis://redis:6379/2"

    # --- storage -----------------------------------------------------------
    aws_region: str = "us-east-1"
    s3_bucket: str = "intellidocs-dev"
    s3_endpoint_url: str | None = None
    s3_public_endpoint_url: str | None = None
    s3_force_path_style: bool = False
    s3_presign_ttl: int = Field(default=900, ge=60)

    # --- ai providers ------------------------------------------------------
    llm_provider: str = "gemini"
    llm_model: str = "gemini-3.5-flash"
    llm_model_light: str = "gemini-3.5-flash-lite"
    embedding_provider: str = "gemini"
    embedding_model: str = "gemini-embedding-001"
    embedding_dim: int = 1536
    embedding_batch_size: int = Field(default=50, ge=1, le=100)
    pinecone_index: str = "intellidocs-dev"
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"
    pinecone_host: str | None = None
    gemini_api_key: str | None = None
    pinecone_api_key: str | None = None
    cohere_api_key: str | None = None
    rerank_enabled: bool = True
    rerank_model: str = "rerank-v3.5"

    # --- retrieval ---------------------------------------------------------
    rag_rewrite_enabled: bool = True
    rag_dense_top_k: int = Field(default=50, ge=1, le=200)
    rag_bm25_top_k: int = Field(default=50, ge=1, le=200)
    rag_final_top_k: int = Field(default=8, ge=1, le=50)
    rag_rerank_candidates: int = Field(default=24, ge=1, le=100)
    rag_rrf_k: int = Field(default=60, ge=1)

    # --- chat / agents -----------------------------------------------------
    chat_checkpointer: bool = True
    chat_history_turns: int = Field(default=6, ge=1, le=20)
    chat_top_k: int = Field(default=6, ge=1, le=20)
    chat_grounding_threshold: float = Field(default=0.6, ge=0.0, le=1.0)

    # --- extraction / comparison -------------------------------------------
    extract_max_document_chars: int = Field(default=24000, ge=1000)
    compare_max_document_chars: int = Field(default=12000, ge=1000)

    # --- processing --------------------------------------------------------
    ocr_enabled: bool = True
    ocr_min_chars_per_page: int = 40
    ocr_language: str = "eng"
    ocr_dpi: int = Field(default=300, ge=150, le=600)
    parser_version: str = "pymupdf-1.24"
    chunk_size: int = 700
    chunk_overlap: int = 100
    max_upload_mb: int = 100
    max_pages_per_doc: int = 500

    # --- auth --------------------------------------------------------------
    jwt_private_key: str | None = None
    jwt_public_key: str | None = None
    jwt_keys_dir: str = ".secrets"
    jwt_issuer: str = "intellidocs"
    jwt_audience: str = "intellidocs-web"
    access_token_ttl: int = Field(default=900, ge=60)
    refresh_token_ttl: int = Field(default=2_592_000, ge=3600)
    email_verify_ttl: int = Field(default=86_400, ge=300)
    password_reset_ttl: int = Field(default=3_600, ge=300)
    password_min_length: int = Field(default=12, ge=8)
    cookie_domain: str | None = None
    cookie_secure: bool = False
    app_base_url: str = "http://localhost"
    email_from: str = "no-reply@intellidocs.local"

    auth_rate_limit_enabled: bool = True
    auth_login_rate_limit: int = Field(default=5, ge=1)
    auth_login_rate_window: int = Field(default=60, ge=1)
    auth_register_rate_limit: int = Field(default=5, ge=1)
    auth_register_rate_window: int = Field(default=3600, ge=1)

    google_client_id: str | None = None
    google_client_secret: str | None = None
    google_redirect_uri: str = "http://localhost/api/v1/auth/google/callback"

    # --- observability -----------------------------------------------------
    log_level: str = "INFO"
    log_json: bool = False
    sentry_dsn: str | None = None
    otel_exporter_otlp_endpoint: str | None = None

    # --- limits ------------------------------------------------------------
    rate_limit_query_per_min: int = Field(default=30, ge=1)
    rate_limit_enabled: bool = True
    search_rate_limit_per_min: int = Field(default=30, ge=1)
    chat_rate_limit_per_min: int = Field(default=20, ge=1)
    intelligence_rate_limit_per_min: int = Field(default=10, ge=1)
    report_rate_limit_per_min: int = Field(default=10, ge=1)
    upload_rate_limit_per_min: int = Field(default=30, ge=1)

    # --- billing -----------------------------------------------------------
    billing_allow_plan_change: bool = True
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None

    @field_validator("api_prefix")
    @classmethod
    def _normalise_prefix(cls, value: str) -> str:
        if not value.startswith("/"):
            value = f"/{value}"
        return value.rstrip("/")

    @field_validator("app_db_user")
    @classmethod
    def _validate_role_name(cls, value: str) -> str:
        if not _ROLE_NAME.match(value):
            raise ValueError("app_db_user must be a safe postgres role name")
        return value

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.env.lower() in {"production", "prod"}

    @property
    def runtime_database_url(self) -> str:
        """Connection string for API/worker traffic (RLS-enforced role)."""
        return self.app_database_url or self.database_url


@lru_cache
def get_settings() -> Settings:
    """Return a process-wide cached Settings instance."""
    return Settings()
