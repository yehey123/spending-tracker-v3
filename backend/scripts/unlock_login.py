"""Unlock password login for an account, for when the only admin is locked out.

Usage (from backend/, with APP_DB_URL set):

    python -m scripts.unlock_login you@example.com
"""

import asyncio
import sys

from sqlalchemy import select

import src.domain.models  # noqa: F401 — registers all ORM models
from src.db.session import engine, get_admin_db
from src.domain.models.user import User


async def unlock_login(email: str) -> bool:
    """Clear the failed-login count. False if there is no such account."""
    async with get_admin_db() as db:
        user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
        if user is None:
            return False
        user.clear_failed_logins()
        await db.commit()
        return True


async def _main(email: str) -> bool:
    try:
        return await unlock_login(email)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: python -m scripts.unlock_login you@example.com")
    if not asyncio.run(_main(sys.argv[1])):
        sys.exit("No account with that email.")
    print("Login unlocked.")
