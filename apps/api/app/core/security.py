"""Password hashing, password policy, RSA keys and JWT primitives."""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.config import Settings, get_settings
from app.core.errors import AppError

_hasher = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, hash_len=32, salt_len=16)

_COMMON_PASSWORDS = {
    "password1234",
    "password12345",
    "qwertyuiop12",
    "intellidocs123",
    "letmein123456",
    "administrator1",
    "welcome123456",
}


class AuthError(AppError):
    """401/403 authentication failure rendered as problem+json."""

    def __init__(self, title: str = "Not authenticated", detail: str | None = None) -> None:
        super().__init__(status_code=401, title=title, detail=detail, code="not_authenticated")


class PermissionDenied(AppError):
    def __init__(self, detail: str | None = None) -> None:
        super().__init__(
            status_code=403, title="Forbidden", detail=detail, code="permission_denied"
        )


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_problems(password: str, settings: Settings | None = None) -> list[str]:
    """Return human-readable policy violations (empty when acceptable)."""
    settings = settings or get_settings()
    problems: list[str] = []
    if len(password) < settings.password_min_length:
        problems.append(f"must be at least {settings.password_min_length} characters")
    if not re.search(r"[A-Za-z]", password):
        problems.append("must contain a letter")
    if not re.search(r"\d", password):
        problems.append("must contain a digit")
    if password.lower() in _COMMON_PASSWORDS:
        problems.append("is too common")
    return problems


def _generate_keypair(private_path: Path, public_path: Path) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    public_pem = key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    private_path.write_bytes(private_pem)
    public_path.write_bytes(public_pem)
    private_path.chmod(0o600)


@lru_cache
def get_jwt_keys() -> tuple[str, str]:
    """Return ``(private_pem, public_pem)``.

    In production both keys must be provided via env. In development a keypair is
    generated once into ``settings.jwt_keys_dir`` (git-ignored).
    """
    settings = get_settings()
    if settings.jwt_private_key and settings.jwt_public_key:
        return settings.jwt_private_key, settings.jwt_public_key

    if settings.is_production:
        raise RuntimeError("JWT_PRIVATE_KEY and JWT_PUBLIC_KEY are required in production")

    keys_dir = Path(settings.jwt_keys_dir)
    private_path = keys_dir / "jwt_private.pem"
    public_path = keys_dir / "jwt_public.pem"
    if not (private_path.exists() and public_path.exists()):
        keys_dir.mkdir(parents=True, exist_ok=True)
        _generate_keypair(private_path, public_path)
    return private_path.read_text(), public_path.read_text()


def _settings() -> Settings:
    return get_settings()


def _base_claims(*, subject: str, token_type: str, ttl: int, **extra: Any) -> dict[str, Any]:
    settings = _settings()
    now = datetime.now(UTC)
    return {
        "sub": subject,
        "typ": token_type,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "iat": now,
        "exp": now + timedelta(seconds=ttl),
        "jti": str(uuid.uuid4()),
        **extra,
    }


def encode_token(claims: dict[str, Any]) -> str:
    private_key, _ = get_jwt_keys()
    return jwt.encode(claims, private_key, algorithm="RS256")


def decode_token(token: str, *, expected_type: str | None = None) -> dict[str, Any]:
    settings = _settings()
    _, public_key = get_jwt_keys()
    try:
        claims: dict[str, Any] = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "typ", "jti"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise AuthError("Session expired", "The token has expired") from exc
    except jwt.PyJWTError as exc:
        raise AuthError("Invalid token", "The token could not be verified") from exc
    if expected_type is not None and claims.get("typ") != expected_type:
        raise AuthError("Invalid token", "Unexpected token type")
    return claims


def create_access_token(
    *, user_id: uuid.UUID, org_id: uuid.UUID, role: str, session_id: str
) -> tuple[str, int]:
    settings = _settings()
    claims = _base_claims(
        subject=str(user_id),
        token_type="access",
        ttl=settings.access_token_ttl,
        org=str(org_id),
        role=role,
        sid=session_id,
    )
    return encode_token(claims), settings.access_token_ttl


def create_refresh_token(
    *, user_id: uuid.UUID, org_id: uuid.UUID, role: str, session_id: str
) -> tuple[str, int]:
    settings = _settings()
    claims = _base_claims(
        subject=str(user_id),
        token_type="refresh",
        ttl=settings.refresh_token_ttl,
        org=str(org_id),
        role=role,
        sid=session_id,
    )
    return encode_token(claims), settings.refresh_token_ttl


def session_record(*, user_id: uuid.UUID, org_id: uuid.UUID, role: str, session_id: str) -> str:
    return json.dumps(
        {
            "user_id": str(user_id),
            "org_id": str(org_id),
            "role": role,
            "session_id": session_id,
            "created_at": datetime.now(UTC).isoformat(),
        }
    )


def create_purpose_token(
    *, user_id: uuid.UUID, purpose: str, ttl: int, extra: dict[str, Any] | None = None
) -> str:
    claims = _base_claims(
        subject=str(user_id),
        token_type=f"purpose:{purpose}",
        ttl=ttl,
        **({"purpose": purpose} | (extra or {})),
    )
    return encode_token(claims)


def decode_purpose_token(token: str, purpose: str) -> dict[str, Any]:
    return decode_token(token, expected_type=f"purpose:{purpose}")
