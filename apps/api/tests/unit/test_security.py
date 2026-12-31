"""Unit tests for password hashing, policy and JWT primitives."""

from __future__ import annotations

import uuid

import pytest
from app.core.config import get_settings
from app.core.security import (
    AuthError,
    create_access_token,
    create_purpose_token,
    decode_purpose_token,
    decode_token,
    hash_password,
    password_problems,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("CorrectHorse9attery")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "CorrectHorse9attery")
    assert not verify_password(hashed, "wrong-password")


def test_password_policy() -> None:
    assert password_problems("short1") != []
    assert password_problems("alllettersonly") != []
    assert password_problems("password1234") != []
    assert password_problems("LongEnough123") == []


def test_access_token_roundtrip() -> None:
    user_id, org_id = uuid.uuid4(), uuid.uuid4()
    token, expires_in = create_access_token(
        user_id=user_id, org_id=org_id, role="owner", session_id="sid-1"
    )

    claims = decode_token(token, expected_type="access")

    assert claims["sub"] == str(user_id)
    assert claims["org"] == str(org_id)
    assert claims["role"] == "owner"
    assert claims["sid"] == "sid-1"
    assert expires_in == get_settings().access_token_ttl


def test_token_type_is_enforced() -> None:
    token, _ = create_access_token(
        user_id=uuid.uuid4(), org_id=uuid.uuid4(), role="member", session_id="sid-2"
    )

    with pytest.raises(AuthError):
        decode_token(token, expected_type="refresh")


def test_purpose_token_roundtrip() -> None:
    user_id = uuid.uuid4()
    token = create_purpose_token(user_id=user_id, purpose="password_reset", ttl=60)

    claims = decode_purpose_token(token, "password_reset")

    assert claims["sub"] == str(user_id)
    assert claims["purpose"] == "password_reset"

    with pytest.raises(AuthError):
        decode_purpose_token(token, "verify_email")
