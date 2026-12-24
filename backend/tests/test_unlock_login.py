"""scripts.unlock_login: clears a lock and reports unknown accounts."""

from contextlib import asynccontextmanager

import pytest

from scripts import unlock_login as script
from src.core.config import settings
from src.domain.models.user import User


@pytest.mark.asyncio
async def test_unlock_login_clears_lock(db_session, monkeypatch) -> None:
    @asynccontextmanager
    async def _test_db():
        yield db_session

    monkeypatch.setattr(script, "get_admin_db", _test_db)
    user = User(email="locked@test.com", failed_login_count=0)
    for _ in range(settings.login_max_attempts):
        user.record_failed_login()
    db_session.add(user)
    await db_session.commit()
    assert user.login_locked_until is not None

    assert await script.unlock_login("locked@test.com") is True
    await db_session.refresh(user)
    assert user.login_locked_until is None
    assert user.failed_login_count == 0

    assert await script.unlock_login("nobody@test.com") is False
