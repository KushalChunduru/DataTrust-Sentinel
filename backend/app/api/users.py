import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_default_org_id, get_session
from app.auth import (
    CurrentUser,
    blacklist_token,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    hash_token,
    require_permission,
    role_name,
    verify_password,
)
from app.config import settings
from app.models.user import RefreshToken, User
from app.schemas.user import (
    RefreshRequest,
    RoleAssignment,
    TokenResponse,
    UserCreate,
    UserLogin,
    UserProfile,
    UserResponse,
)
from app.services.roles import set_user_role

router = APIRouter()


def _profile(user: User) -> UserProfile:
    return UserProfile(**UserResponse.model_validate(user).model_dump(), role=role_name(user))


async def _issue_tokens(db: AsyncSession, user: User) -> TokenResponse:
    access_token, _ = create_access_token(user.id, user.org_id)
    refresh_token, expires_at = create_refresh_token(user.id, user.org_id)
    db.add(RefreshToken(user_id=user.id, token_hash=hash_token(refresh_token), expires_at=expires_at))
    # Committed before responding, so the client can use the refresh token immediately.
    await db.commit()
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/register", response_model=UserResponse, status_code=201)
async def register_user(body: UserCreate, db: AsyncSession = Depends(get_session)):
    """Register a user."""
    org_id = get_default_org_id()
    existing = await db.execute(select(User.id).where(User.org_id == org_id, User.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        org_id=org_id,
        email=body.email,
        display_name=body.display_name,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return UserResponse.model_validate(user)


@router.post("/login", response_model=TokenResponse)
async def login(body: UserLogin, request: Request, db: AsyncSession = Depends(get_session)):
    """Exchange credentials for access and refresh tokens. Rate limited per address."""
    result = await db.execute(select(User).where(User.org_id == get_default_org_id(), User.email == body.email))
    user = result.scalar_one_or_none()

    if not verify_password(body.password, user.password_hash if user else None) or user is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled")

    request.state.user_id, request.state.org_id = str(user.id), str(user.org_id)  # for the audit log
    user.last_login_at = datetime.now(UTC)
    return await _issue_tokens(db, user)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, db: AsyncSession = Depends(get_session)):
    """Rotate a refresh token for a new token pair."""
    invalid = HTTPException(status_code=401, detail="Invalid or expired refresh token")
    if decode_token(body.refresh_token, "refresh") is None:
        raise invalid

    # Revoke and read in one statement, so a token cannot be exchanged twice.
    result = await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.token_hash == hash_token(body.refresh_token),
            RefreshToken.revoked.is_(False),
            RefreshToken.expires_at > datetime.now(UTC),
        )
        .values(revoked=True)
        .returning(RefreshToken.user_id)
    )
    user_id = result.scalar_one_or_none()
    if user_id is None:
        raise invalid

    user = await db.get(User, user_id)
    if not user or not user.is_active:
        raise invalid
    return await _issue_tokens(db, user)


@router.post("/logout")
async def logout(
    body: RefreshRequest,
    request: Request,
    user: CurrentUser,
    db: AsyncSession = Depends(get_session),
):
    """Revoke the current tokens."""
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.token_hash == hash_token(body.refresh_token), RefreshToken.user_id == user.id)
        .values(revoked=True)
    )
    await db.commit()
    await blacklist_token(getattr(request.app.state, "redis", None), request.state.token_payload)
    return {"message": "Logged out"}


@router.get("/me", response_model=UserProfile)
async def get_me(user: CurrentUser):
    """The signed-in user."""
    return _profile(user)


@router.get("", tags=["Admin"], response_model=list[UserProfile])
async def list_users(_auth=require_permission("users", "r"), db: AsyncSession = Depends(get_session)):
    """List users (admin)."""
    result = await db.execute(select(User).where(User.org_id == _auth.org_id).order_by(User.created_at))
    return [_profile(u) for u in result.scalars().all()]


@router.put("/{user_id}/role", tags=["Admin"], response_model=UserProfile)
async def assign_role(
    user_id: uuid.UUID,
    body: RoleAssignment,
    _auth=require_permission("users", "u"),
    db: AsyncSession = Depends(get_session),
):
    """Change a user's role (admin)."""
    user = await db.get(User, user_id)
    if not user or user.org_id != _auth.org_id:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == _auth.id and body.role != "admin":
        raise HTTPException(status_code=409, detail="Administrators cannot remove their own admin role")
    await set_user_role(db, user, body.role, granted_by=_auth)
    await db.commit()
    await db.refresh(user, attribute_names=["roles"])
    return _profile(user)
