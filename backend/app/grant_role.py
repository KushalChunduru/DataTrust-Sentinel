"""Grant a role from the command line, e.g. to create the first administrator.

Usage: python -m app.grant_role <email> <admin|steward|engineer|analyst|viewer>
"""

import asyncio
import sys

from sqlalchemy import select

from app.api.deps import get_default_org_id
from app.auth import ROLE_HIERARCHY
from app.database import async_session_factory, engine
from app.models.user import User
from app.services.roles import set_user_role


async def grant(email: str, role: str) -> None:
    async with async_session_factory() as db:
        result = await db.execute(select(User).where(User.org_id == get_default_org_id(), User.email == email))
        user = result.scalar_one_or_none()
        if user is None:
            raise SystemExit(f"No user with email {email}; register the account first")
        await set_user_role(db, user, role)
        await db.commit()
    await engine.dispose()
    print(f"{email} is now {role}")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in ROLE_HIERARCHY:
        raise SystemExit(__doc__)
    asyncio.run(grant(sys.argv[1], sys.argv[2]))
