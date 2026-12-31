import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.schemas.common import ORMBase, RequestModel


def _within_bcrypt_limit(value: str) -> str:
    if len(value.encode()) > 72:
        raise ValueError("Password must be at most 72 bytes")
    return value


# Passwords are taken exactly as typed: surrounding spaces are part of the secret.
Password = Annotated[str, StringConstraints(strip_whitespace=False), AfterValidator(_within_bcrypt_limit)]

RoleName = Literal["admin", "steward", "engineer", "analyst", "viewer"]


class UserCreate(RequestModel):
    email: str = Field(min_length=3, max_length=320)
    display_name: str = Field(min_length=1, max_length=255)
    password: Annotated[Password, Field(min_length=8)]


class UserLogin(RequestModel):
    email: str = Field(max_length=320)
    password: Password


class UserResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    email: str
    display_name: str
    avatar_url: str | None
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class UserProfile(UserResponse):
    role: RoleName


class RoleAssignment(RequestModel):
    role: RoleName


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshRequest(RequestModel):
    refresh_token: str = Field(max_length=4096)
