"""Create the owner's admin account on an invite-only deployment.

Usage (from backend/, with DATABASE_URL / APP_DB_URL set and migrations applied):

    python -m scripts.create_admin you@example.com

Prompts for the password (or reads ADMIN_PASSWORD, for non-interactive use).
Safe to rerun: an existing account is left unchanged.
"""

import asyncio
import getpass
import os
import sys

from sqlalchemy import select

import src.domain.models  # noqa: F401 — registers all ORM models
from src.core.auth import hash_password
from src.core.bootstrap import BOOTSTRAP_KEY
from src.db.session import engine, get_admin_db
from src.domain.models.user import SystemConfig, User

MIN_PASSWORD_LENGTH = 12


async def create_admin(email: str, password: str) -> bool:
    """Create an admin and close the first-user bootstrap. False if the email exists."""
    async with get_admin_db() as db:
        if (await db.execute(select(User).where(User.email == email))).scalar_one_or_none():
            return False
        db.add(User(email=email, password_hash=hash_password(password), is_admin=True))
        config = await db.get(SystemConfig, BOOTSTRAP_KEY)
        if config is None:
            db.add(SystemConfig(key=BOOTSTRAP_KEY, value="true"))
        else:
            config.value = "true"
        await db.commit()
        return True


async def _main(email: str, password: str) -> None:
    try:
        created = await create_admin(email, password)
    finally:
        await engine.dispose()
    print("Admin account created." if created else "Account already exists; nothing changed.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or "@" not in sys.argv[1]:
        sys.exit("Usage: python -m scripts.create_admin you@example.com")
    pw = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Password: ")
    if len(pw) < MIN_PASSWORD_LENGTH or len(pw.encode()) > 72:
        sys.exit(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters and at most 72 bytes."
        )
    asyncio.run(_main(sys.argv[1], pw))
