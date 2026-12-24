"""scripts.create_admin: creates one admin, closes the bootstrap, is safe to rerun."""

from contextlib import asynccontextmanager

import pytest
from sqlalchemy import select

from scripts import create_admin as script
from src.core.auth import verify_password
from src.core.bootstrap import BOOTSTRAP_KEY
from src.domain.models.user import SystemConfig, User


@pytest.mark.asyncio
async def test_create_admin_then_rerun_changes_nothing(db_session, monkeypatch) -> None:
    @asynccontextmanager
    async def _test_db():
        yield db_session

    monkeypatch.setattr(script, "get_admin_db", _test_db)

    assert await script.create_admin("owner@test.com", "first-password") is True
    assert await script.create_admin("owner@test.com", "other-password") is False

    user = (
        await db_session.execute(select(User).where(User.email == "owner@test.com"))
    ).scalar_one()
    assert user.is_admin
    assert verify_password("first-password", user.password_hash)
    assert (await db_session.get(SystemConfig, BOOTSTRAP_KEY)).value == "true"
