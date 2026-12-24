"""Tests for JWT authentication (E12/E13).

Spec:
  A1. POST /auth/register with valid email+password → 200, returns access_token.
  A2. POST /auth/login with correct credentials → 200, returns access_token.
  A3. POST /auth/login with wrong password → 401.
  A4. Bearer JWT on protected route → 200.
  A5. No auth header on protected route → 401.
  A6. GET /health is public — no token needed.
"""

from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from src.core.config import settings
from src.domain.models.user import User


@pytest.fixture
def open_registration(monkeypatch) -> None:
    monkeypatch.setattr(settings, "allow_open_registration", True)


@pytest.mark.asyncio
async def test_register_returns_token(client, open_registration) -> None:
    """Valid registration returns an access_token (A1)."""
    res = await client.post(
        "/auth/register",
        json={"email": "new_auth_test@test.com", "password": "StrongPass1!"},
    )
    assert res.status_code in (200, 201)
    body = res.json()
    assert "access_token" in body
    assert body["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_correct_credentials(client, open_registration) -> None:
    """Correct email+password returns access_token (A2)."""
    await client.post(
        "/auth/register",
        json={"email": "login_test@test.com", "password": "StrongPass1!"},
    )
    res = await client.post(
        "/auth/login",
        json={"email": "login_test@test.com", "password": "StrongPass1!"},
    )
    assert res.status_code == 200
    assert "access_token" in res.json()


@pytest.mark.asyncio
async def test_login_wrong_password(client, open_registration) -> None:
    """Wrong password → 401 (A3)."""
    await client.post(
        "/auth/register",
        json={"email": "wrongpw@test.com", "password": "StrongPass1!"},
    )
    res = await client.post(
        "/auth/login",
        json={"email": "wrongpw@test.com", "password": "WrongPassword!"},
    )
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_health_public(client) -> None:
    """GET /health is accessible without any token (A6)."""
    res = await client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"


def test_access_token_lifetime_honours_setting(monkeypatch) -> None:
    """ACCESS_TOKEN_EXPIRE_MINUTES (settings.access_token_expire_minutes) sets the JWT exp."""
    import uuid

    import jwt as pyjwt

    from src.core.auth import ALGORITHM, create_access_token
    from src.core.config import Settings, settings

    assert Settings().access_token_expire_minutes == 15  # default unchanged

    monkeypatch.setattr(settings, "access_token_expire_minutes", 1)
    payload = pyjwt.decode(
        create_access_token(uuid.uuid4()),
        settings.jwt_secret,
        algorithms=[ALGORITHM],
    )
    assert payload["exp"] - payload["iat"] == 60

    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "7")
    assert Settings().access_token_expire_minutes == 7


@pytest.mark.asyncio
@pytest.mark.parametrize("invite", [{}, {"invite_token": ""}, {"invite_token": None}])
async def test_register_without_invite_rejected(client, db_session, invite) -> None:
    """Registration is invite-only by default and creates no user."""
    res = await client.post(
        "/auth/register",
        json={"email": "stranger@test.com", "password": "StrongPass1!", **invite},
    )
    assert res.status_code == 403
    found = await db_session.execute(select(User).where(User.email == "stranger@test.com"))
    assert found.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_register_with_bogus_invite_rejected(client) -> None:
    res = await client.post(
        "/auth/register",
        json={"email": "stranger@test.com", "password": "StrongPass1!", "invite_token": "nope"},
    )
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_google_callback_does_not_create_uninvited_user(client, db_session) -> None:
    """Google sign-in must not bypass the invite gate."""
    info = {"sub": "g-1", "email": "stranger@gmail.com", "name": "S"}
    with patch("src.api.routes.auth.fetch_google_userinfo", AsyncMock(return_value=info)):
        res = await client.get("/auth/google/callback", params={"code": "c", "state": "s"})
    assert res.status_code == 403
    found = await db_session.execute(select(User).where(User.email == "stranger@gmail.com"))
    assert found.scalar_one_or_none() is None
