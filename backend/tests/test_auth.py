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
import pytest_asyncio
from sqlalchemy import select

from src.core.auth import hash_password
from src.core.config import settings
from src.domain.models.user import OAuthAccount, User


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


GOOGLE_STATE = "state-abc"


def _state_cookie(value: str = GOOGLE_STATE) -> dict:
    return {"Cookie": f"oauth_state={value}"}


@pytest.mark.asyncio
async def test_google_callback_does_not_create_uninvited_user(client, db_session) -> None:
    """Google sign-in must not bypass the invite gate."""
    info = {"sub": "g-1", "email": "stranger@gmail.com", "name": "S", "email_verified": True}
    with patch("src.api.routes.auth.fetch_google_userinfo", AsyncMock(return_value=info)):
        res = await client.get(
            "/auth/google/callback",
            params={"code": "c", "state": GOOGLE_STATE},
            headers=_state_cookie(),
        )
    assert res.status_code == 403
    found = await db_session.execute(select(User).where(User.email == "stranger@gmail.com"))
    assert found.scalar_one_or_none() is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("state", "headers"),
    [
        ("forged", _state_cookie()),        # mismatch
        ("é", _state_cookie()),              # non-ASCII mismatch must not raise
        ("", _state_cookie("")),             # empty state and empty cookie
        (GOOGLE_STATE, {}),                  # cookie missing
    ],
)
async def test_google_callback_rejects_bad_state_before_calling_google(client, state, headers) -> None:
    fetch = AsyncMock()
    with patch("src.api.routes.auth.fetch_google_userinfo", fetch):
        res = await client.get(
            "/auth/google/callback",
            params={"code": "c", "state": state},
            headers=headers,
        )
    assert res.status_code == 400
    assert res.json()["detail"] == "Invalid OAuth state."
    fetch.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("verified", [False, "false", None])
async def test_google_callback_requires_verified_email_to_link(client, db_session, verified) -> None:
    email = f"unverified-{verified}@gmail.com"
    user = User(email=email, display_name="U")
    db_session.add(user)
    await db_session.commit()
    info = {"sub": f"g-unv-{verified}", "email": email, "name": "U"}
    if verified is not None:
        info["email_verified"] = verified
    with patch("src.api.routes.auth.fetch_google_userinfo", AsyncMock(return_value=info)):
        res = await client.get(
            "/auth/google/callback",
            params={"code": "c", "state": GOOGLE_STATE},
            headers=_state_cookie(),
        )
    assert res.status_code == 403
    assert res.json()["detail"] == "Google email is not verified."
    link = await db_session.execute(
        select(OAuthAccount).where(OAuthAccount.provider_sub == f"g-unv-{verified}")
    )
    assert link.scalar_one_or_none() is None


@pytest.mark.asyncio
@pytest.mark.parametrize("verified", [True, "true"])
async def test_google_callback_links_verified_existing_user(client, db_session, verified) -> None:
    email = f"verified-{verified}@gmail.com"
    user = User(email=email, display_name="V")
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    info = {"sub": f"g-ver-{verified}", "email": email, "name": "V", "email_verified": verified}
    with patch("src.api.routes.auth.fetch_google_userinfo", AsyncMock(return_value=info)):
        res = await client.get(
            "/auth/google/callback",
            params={"code": "c", "state": GOOGLE_STATE},
            headers=_state_cookie(),
        )
    assert res.status_code == 200
    assert "access_token" in res.json()
    link = await db_session.execute(
        select(OAuthAccount).where(OAuthAccount.provider_sub == f"g-ver-{verified}")
    )
    assert link.scalar_one().user_id == user.id
    assert any(h.startswith('oauth_state=""') for h in res.headers.get_list("set-cookie"))


@pytest.mark.asyncio
async def test_google_login_sets_state_cookie(client) -> None:
    class _Discovery:
        def json(self) -> dict:
            return {"authorization_endpoint": "https://accounts.example.test/auth"}

    class _FakeHttp:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc) -> bool:
            return False

        async def get(self, url):
            return _Discovery()

    class _FakeOAuth:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc) -> bool:
            return False

        def create_authorization_url(self, endpoint):
            return "https://accounts.example.test/auth?state=xyz", "xyz"

    with patch("httpx.AsyncClient", _FakeHttp), patch(
        "src.api.routes.auth.make_google_client", return_value=_FakeOAuth()
    ):
        res = await client.get("/auth/google")
    assert res.status_code == 200
    assert res.json() == {"url": "https://accounts.example.test/auth?state=xyz", "state": "xyz"}
    cookie = next(h for h in res.headers.get_list("set-cookie") if h.startswith("oauth_state=xyz"))
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Max-Age=600" in cookie
    assert "Path=/" in cookie
    assert ("Secure" in cookie) == (settings.app_env == "production")


# ── Login attempt limit ─────────────────────────────────────────────────────

LOCK_EMAIL = "lock_test@test.com"
RIGHT = "StrongPass1!"


@pytest_asyncio.fixture
async def lock_user(db_session) -> User:
    user = User(email=LOCK_EMAIL, password_hash=hash_password(RIGHT))
    db_session.add(user)
    await db_session.commit()
    return user


async def _login(client, password: str) -> int:
    res = await client.post("/auth/login", json={"email": LOCK_EMAIL, "password": password})
    return res.status_code


async def _fail(client, times: int) -> None:
    for _ in range(times):
        assert await _login(client, "wrong") == 401


@pytest.mark.asyncio
async def test_login_locks_for_a_month_after_five_failures(client, db_session, lock_user) -> None:
    from datetime import datetime, timedelta, timezone

    await _fail(client, 5)
    assert await _login(client, RIGHT) == 401

    await db_session.refresh(lock_user)
    remaining = lock_user.login_locked_until - datetime.now(tz=timezone.utc)
    assert timedelta(days=29) < remaining <= timedelta(days=30)


@pytest.mark.asyncio
async def test_parallel_guesses_are_all_counted(client, db_session, lock_user) -> None:
    import asyncio

    await asyncio.gather(*(_login(client, "wrong") for _ in range(5)))
    await db_session.refresh(lock_user)
    assert lock_user.failed_login_count == 5


@pytest.mark.asyncio
async def test_correct_login_clears_failures(client, lock_user) -> None:
    await _fail(client, 4)
    assert await _login(client, RIGHT) == 200
    await _fail(client, 4)
    assert await _login(client, RIGHT) == 200


@pytest.mark.asyncio
async def test_lock_ends_and_count_restarts_after_reset_time(client, db_session, lock_user) -> None:
    from datetime import datetime, timedelta, timezone

    await _fail(client, 5)
    await db_session.refresh(lock_user)
    lock_user.failed_login_reset_at = datetime.now(tz=timezone.utc) - timedelta(seconds=1)
    await db_session.commit()

    await _fail(client, 1)
    await db_session.refresh(lock_user)
    assert lock_user.failed_login_count == 1
    assert await _login(client, RIGHT) == 200


@pytest.mark.asyncio
async def test_admin_sees_lock_and_can_unlock(client, lock_user) -> None:
    await _fail(client, 5)
    users = (await client.get("/admin/users")).json()["users"]
    assert next(u for u in users if u["email"] == LOCK_EMAIL)["login_locked_until"]

    res = await client.post(f"/admin/users/{lock_user.id}/unlock")
    assert res.status_code == 200
    assert res.json()["login_locked_until"] is None
    assert await _login(client, RIGHT) == 200
