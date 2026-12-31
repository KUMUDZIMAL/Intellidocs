"""Authentication request/response models."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RegisterRequest(_StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    name: str = Field(min_length=2, max_length=120)
    org_name: str = Field(min_length=2, max_length=200)


class LoginRequest(_StrictModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    org_id: uuid.UUID | None = None


class RefreshRequest(_StrictModel):
    refresh_token: str | None = None


class VerifyEmailRequest(_StrictModel):
    token: str = Field(min_length=10)


class PasswordResetRequest(_StrictModel):
    email: EmailStr


class PasswordResetConfirm(_StrictModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=1, max_length=256)


class SwitchOrgRequest(_StrictModel):
    org_id: uuid.UUID

    @field_validator("org_id")
    @classmethod
    def _require_uuid(cls, value: uuid.UUID) -> uuid.UUID:
        return value


class UserSummary(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    status: str
    email_verified: bool


class OrganizationSummary(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    plan: str


class MembershipSummary(BaseModel):
    org_id: uuid.UUID
    org_name: str
    org_slug: str
    role: str


class AuthSessionResponse(BaseModel):
    user: UserSummary
    organization: OrganizationSummary
    memberships: list[MembershipSummary]
    access_token: str
    expires_in: int
    csrf_token: str


class MeResponse(BaseModel):
    user: UserSummary
    memberships: list[MembershipSummary]
    active_org_id: uuid.UUID


class OkResponse(BaseModel):
    ok: bool = True
