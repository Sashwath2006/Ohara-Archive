"""Gate 6 tests: Clerk auth dependency + island share CRUD + public query."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from ohara.main import app

# ── Fixtures ──────────────────────────────────────────────────────────────────

pytestmark = pytest.mark.asyncio


@pytest.fixture
def island_id() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def share_token() -> str:
    return "test_share_token_abcdef123456"


# ── auth.py unit tests ────────────────────────────────────────────────────────


class TestGetOptionalUserId:
    """Tests for the get_optional_user_id FastAPI dependency."""

    async def test_no_auth_header_returns_none(self):
        from ohara.core.auth import get_optional_user_id

        req = MagicMock()
        req.headers = {}
        result = await get_optional_user_id(req)
        assert result is None

    async def test_non_bearer_scheme_returns_none(self):
        from ohara.core.auth import get_optional_user_id

        req = MagicMock()
        req.headers = {"Authorization": "Basic dXNlcjpwYXNz"}
        result = await get_optional_user_id(req)
        assert result is None

    async def test_valid_bearer_calls_verify(self):
        from ohara.core.auth import get_optional_user_id

        req = MagicMock()
        req.headers = {"Authorization": "Bearer valid.jwt.token"}

        with (
            patch(
                "ohara.core.auth.settings"
            ) as mock_settings,
            patch(
                "ohara.core.auth._verify_clerk_jwt",
                new_callable=AsyncMock,
                return_value="user_abc",
            ),
        ):
            mock_settings.CLERK_SECRET_KEY = "sk_test_xxx"
            result = await get_optional_user_id(req)

        assert result == "user_abc"

    async def test_no_clerk_key_returns_none(self):
        """When CLERK_SECRET_KEY is empty (dev mode), skip validation."""
        from ohara.core.auth import get_optional_user_id

        req = MagicMock()
        req.headers = {"Authorization": "Bearer some.token"}

        with patch("ohara.core.auth.settings") as mock_settings:
            mock_settings.CLERK_SECRET_KEY = ""
            result = await get_optional_user_id(req)

        assert result is None

    async def test_invalid_jwt_returns_none(self):
        """get_optional_user_id swallows auth errors (optional dep)."""
        from ohara.core.auth import get_optional_user_id

        req = MagicMock()
        req.headers = {"Authorization": "Bearer bad.token"}

        with (
            patch("ohara.core.auth.settings") as mock_settings,
            patch(
                "ohara.core.auth._verify_clerk_jwt",
                new_callable=AsyncMock,
                side_effect=HTTPException(status_code=401, detail="bad"),
            ),
        ):
            mock_settings.CLERK_SECRET_KEY = "sk_test_xxx"
            result = await get_optional_user_id(req)

        assert result is None


class TestRequireUserId:
    async def test_raises_401_when_no_user(self):
        from ohara.core.auth import require_user_id

        with pytest.raises(HTTPException) as exc_info:
            await require_user_id(user_id=None)
        assert exc_info.value.status_code == 401

    async def test_passes_through_when_user_present(self):
        from ohara.core.auth import require_user_id

        result = await require_user_id(user_id="user_xyz")
        assert result == "user_xyz"


# ── Share router tests ────────────────────────────────────────────────────────


def _mock_session_factory(island=None, share=None):
    """Return an async session mock pre-loaded with given objects."""
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=False)

    async def _get(model, pk):
        if island and model.__name__ == "Island":
            return island
        if share and model.__name__ == "IslandShare":
            return share
        return None

    session.get = AsyncMock(side_effect=_get)
    session.add = MagicMock()
    session.commit = AsyncMock()
    session.refresh = AsyncMock()
    return session


class TestShareRouter:
    async def test_create_share_returns_201(self):
        """POST /api/islands/{id}/share → 201 with token."""
        iid = uuid.uuid4()

        fake_island = MagicMock()
        fake_island.id = iid

        fake_share = MagicMock()
        fake_share.id = uuid.uuid4()
        fake_share.island_id = iid
        fake_share.token = "tok_abc"
        fake_share.created_by = None
        fake_share.expires_at = datetime.now(tz=UTC) + timedelta(days=30)
        fake_share.revoked = False

        def _refresh_side_effect(obj):
            if hasattr(obj, "token"):
                obj.id = fake_share.id
                obj.island_id = fake_share.island_id
                obj.token = fake_share.token
                obj.created_by = None
                obj.expires_at = fake_share.expires_at
                obj.revoked = False

        session = _mock_session_factory(island=fake_island)
        session.refresh = AsyncMock(side_effect=_refresh_side_effect)

        from ohara.db.session import get_session
        from ohara.main import app

        app.dependency_overrides[get_session] = lambda: session

        async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.post(
                    f"/api/islands/{iid}/share",
                    json={"expires_in_days": 30},
                )

        app.dependency_overrides.clear()
        assert resp.status_code == 201
        data = resp.json()
        assert "token" in data
        assert data["island_id"] == str(iid)

    async def test_create_share_404_unknown_island(self):
        """POST share on non-existent island → 404."""
        session = _mock_session_factory(island=None)

        from ohara.db.session import get_session

        app.dependency_overrides[get_session] = lambda: session

        async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.post(
                    f"/api/islands/{uuid.uuid4()}/share",
                    json={"expires_in_days": 7},
                )

        app.dependency_overrides.clear()
        assert resp.status_code == 404

    async def test_get_shared_island_ok(self):
        """GET /api/shared/{token} → island name + id."""
        iid = uuid.uuid4()

        fake_share = MagicMock()
        fake_share.island_id = iid
        fake_share.revoked = False
        fake_share.expires_at = datetime.now(tz=UTC) + timedelta(days=1)

        fake_island = MagicMock()
        fake_island.id = iid
        fake_island.name = "Grand Line Research"
        fake_island.description = "Test island"

        session = AsyncMock()
        session.__aenter__ = AsyncMock(return_value=session)
        session.__aexit__ = AsyncMock(return_value=False)
        session.get = AsyncMock(return_value=fake_island)

        scalar_result = MagicMock()
        scalar_result.scalar_one_or_none = MagicMock(return_value=fake_share)
        session.execute = AsyncMock(return_value=scalar_result)

        from ohara.db.session import get_session

        app.dependency_overrides[get_session] = lambda: session

        async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.get("/api/shared/sometoken")

        app.dependency_overrides.clear()
        assert resp.status_code == 200
        data = resp.json()
        assert data["name"] == "Grand Line Research"
        assert "island_id" in data

    async def test_get_shared_island_revoked(self):
        """Revoked share → 410."""
        fake_share = MagicMock()
        fake_share.revoked = True
        fake_share.expires_at = datetime.now(tz=UTC) + timedelta(days=1)

        session = AsyncMock()
        session.__aenter__ = AsyncMock(return_value=session)
        session.__aexit__ = AsyncMock(return_value=False)
        scalar_result = MagicMock()
        scalar_result.scalar_one_or_none = MagicMock(return_value=fake_share)
        session.execute = AsyncMock(return_value=scalar_result)

        from ohara.db.session import get_session

        app.dependency_overrides[get_session] = lambda: session

        async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.get("/api/shared/revokedtoken")

        app.dependency_overrides.clear()
        assert resp.status_code == 410

    async def test_get_shared_island_expired(self):
        """Expired share → 410."""
        fake_share = MagicMock()
        fake_share.revoked = False
        fake_share.expires_at = datetime.now(tz=UTC) - timedelta(days=1)

        session = AsyncMock()
        session.__aenter__ = AsyncMock(return_value=session)
        session.__aexit__ = AsyncMock(return_value=False)
        scalar_result = MagicMock()
        scalar_result.scalar_one_or_none = MagicMock(return_value=fake_share)
        session.execute = AsyncMock(return_value=scalar_result)

        from ohara.db.session import get_session

        app.dependency_overrides[get_session] = lambda: session

        async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.get("/api/shared/expiredtoken")

        app.dependency_overrides.clear()
        assert resp.status_code == 410

    async def test_get_shared_island_not_found(self):
        """Unknown token → 404."""
        session = AsyncMock()
        session.__aenter__ = AsyncMock(return_value=session)
        session.__aexit__ = AsyncMock(return_value=False)
        scalar_result = MagicMock()
        scalar_result.scalar_one_or_none = MagicMock(return_value=None)
        session.execute = AsyncMock(return_value=scalar_result)

        from ohara.db.session import get_session

        app.dependency_overrides[get_session] = lambda: session

        async with AsyncClient(
                transport=ASGITransport(app=app), base_url="http://test"
            ) as client:
                resp = await client.get("/api/shared/unknowntoken")

        app.dependency_overrides.clear()
        assert resp.status_code == 404
