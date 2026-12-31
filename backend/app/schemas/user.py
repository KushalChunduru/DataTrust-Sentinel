import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMBase


class UserCreate(BaseModel):
    email: str = Field(max_length=320)
    display_name: str = Field(max_length=255)
    password: str = Field(min_length=8)


class UserLogin(BaseModel):
    email: str
    password: str


class UserResponse(ORMBase):
    id: uuid.UUID
    org_id: uuid.UUID
    email: str
    display_name: str
    avatar_url: str | None
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
