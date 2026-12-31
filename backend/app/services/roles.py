"""Role assignment."""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Role, User, UserRole


async def set_user_role(db: AsyncSession, user: User, name: str, granted_by: User | None = None) -> None:
    """Replace the user's roles with the single role `name`."""
    result = await db.execute(select(Role).where(Role.org_id == user.org_id))
    role = next((r for r in result.scalars() if r.name.lower() == name), None)
    if role is None:
        raise LookupError(f"Role '{name}' does not exist; run the database migrations")
    await db.execute(delete(UserRole).where(UserRole.user_id == user.id))
    db.add(UserRole(user_id=user.id, role_id=role.id, granted_by=granted_by.id if granted_by else None))
    await db.flush()
