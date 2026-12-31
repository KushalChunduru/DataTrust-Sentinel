"""JWT authentication, password hashing, token revocation and RBAC dependencies."""

import hashlib
import logging
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import get_db
from app.logging_config import user_id_var
from app.models.user import User, UserRole

logger = logging.getLogger(__name__)

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=settings.BCRYPT_ROUNDS)

# Verified against when the account does not exist, so response time does not reveal valid emails.
_DUMMY_HASH = pwd_context.hash("no-such-account")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/users/login", auto_error=False)

ROLE_HIERARCHY: dict[str, int] = {"viewer": 0, "analyst": 1, "engineer": 2, "steward": 3, "admin": 4}


def _row(admin: str, steward: str, engineer: str, analyst: str, viewer: str) -> dict[str, set[str]]:
    return {
        "admin": set(admin),
        "steward": set(steward),
        "engineer": set(engineer),
        "analyst": set(analyst),
        "viewer": set(viewer),
    }


# c = create, r = read, u = update, d = delete
PERMISSION_MATRIX: dict[str, dict[str, set[str]]] = {
    #                      admin   steward engineer analyst viewer
    "sources": _row("crud", "r", "crud", "r", "r"),
    "assets": _row("crud", "ru", "r", "r", "r"),
    "rules": _row("crud", "crud", "r", "r", "r"),
    "anomalies": _row("crud", "ru", "ru", "r", "r"),
    "incidents": _row("crud", "crud", "ru", "r", ""),
    "users": _row("crud", "", "", "", ""),
    "scheduler": _row("crud", "r", "crud", "", ""),
    "alert_channels": _row("crud", "crud", "r", "r", ""),
    "reports": _row("crud", "crud", "crud", "r", "r"),
    "classification": _row("crud", "crud", "r", "r", ""),
    "lineage": _row("crud", "r", "r", "r", "r"),
    "audit": _row("r", "r", "", "", ""),
    "domains": _row("crud", "ru", "r", "r", "r"),
    "settings": _row("crud", "", "", "", ""),
}


def hash_password(password: str) -> str:
    return str(pwd_context.hash(password))


def verify_password(plain: str, hashed: str | None) -> bool:
    if not hashed:
        pwd_context.verify(plain, _DUMMY_HASH)
        return False
    return bool(pwd_context.verify(plain, hashed))


def _create_token(token_type: str, user_id: uuid.UUID, org_id: uuid.UUID, lifetime: timedelta) -> tuple[str, datetime]:
    expire = datetime.now(UTC) + lifetime
    payload = {"sub": str(user_id), "org": str(org_id), "exp": expire, "type": token_type, "jti": str(uuid.uuid4())}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM), expire


def create_access_token(user_id: uuid.UUID, org_id: uuid.UUID) -> tuple[str, datetime]:
    return _create_token("access", user_id, org_id, timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))


def create_refresh_token(user_id: uuid.UUID, org_id: uuid.UUID) -> tuple[str, datetime]:
    return _create_token("refresh", user_id, org_id, timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))


def decode_token(token: str, expected_type: str) -> dict[str, Any] | None:
    """Return the claims of a valid token of the expected type, otherwise None."""
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return None
    if payload.get("type") != expected_type or not payload.get("sub") or not payload.get("jti"):
        return None
    return dict(payload)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# In-process copy of revoked access tokens, used when Redis cannot be reached.
_local_blacklist: dict[str, float] = {}


async def blacklist_token(redis: Any, payload: dict[str, Any]) -> None:
    ttl = int(payload["exp"] - time.time())
    if ttl <= 0:
        return
    for jti, expires in list(_local_blacklist.items()):
        if expires < time.time():
            del _local_blacklist[jti]
    _local_blacklist[payload["jti"]] = payload["exp"]
    if redis:
        try:
            await redis.set(f"blacklist:{payload['jti']}", "1", ex=ttl)
        except Exception:
            logger.warning("Redis unavailable; token revocation is local to this process")


async def is_blacklisted(redis: Any, jti: str) -> bool:
    if jti in _local_blacklist:
        return True
    if redis:
        try:
            return bool(await redis.exists(f"blacklist:{jti}"))
        except Exception:
            logger.warning("Redis unavailable; checking only the local token blacklist")
    return False


ROLE_ALIASES = {"data steward": "steward", "data engineer": "engineer"}


def role_name(user: User) -> str:
    """Highest recognised role of the user; users without a role are viewers."""
    names = [ROLE_ALIASES.get(ur.role.name.lower(), ur.role.name.lower()) for ur in user.roles if ur.role]
    known = [n for n in names if n in ROLE_HIERARCHY]
    return max(known, key=ROLE_HIERARCHY.__getitem__, default="viewer")


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"})


async def get_current_user(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    if not token:
        raise _unauthorized("Not authenticated")

    payload = decode_token(token, "access")
    if payload is None or await is_blacklisted(getattr(request.app.state, "redis", None), payload["jti"]):
        raise _unauthorized("Invalid or expired token")

    result = await db.execute(
        select(User)
        .options(selectinload(User.roles).selectinload(UserRole.role))
        .where(User.id == uuid.UUID(payload["sub"]))
    )
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        raise _unauthorized("User not found or inactive")

    request.state.user_id = str(user.id)
    request.state.org_id = str(user.org_id)
    request.state.token_payload = payload
    user_id_var.set(str(user.id))
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_permission(resource: str, action: str):
    """Dependency that returns the current user if their role allows `action` on `resource`."""
    allowed_roles = {role for role, actions in PERMISSION_MATRIX[resource].items() if action in actions}

    async def _check(user: CurrentUser) -> User:
        if role_name(user) not in allowed_roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail=f"Permission denied: {action} on {resource}")
        return user

    return Depends(_check)
