"""Gate 7 tests — island ownership, auth filtering, sign-in routes."""
from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ohara.core.auth import get_optional_user_id as _auth_dep
from ohara.db.models import Base, Island
from ohara.db.session import get_session
from ohara.main import app

# ---------------------------------------------------------------------------
# In-memory SQLite engine per test module
# ---------------------------------------------------------------------------
TEST_DB = "sqlite+aiosqlite:///:memory:"
engine = create_async_engine(TEST_DB, echo=False)
TestSession = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def _override_session():
    async with TestSession() as s:
        yield s


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    """Create tables, inject session override, teardown after each test."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Inject both overrides for this test
    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[_auth_dep] = lambda: None  # default: unauthed

    yield

    # Restore global state
    app.dependency_overrides.pop(get_session, None)
    app.dependency_overrides.pop(_auth_dep, None)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# ---------------------------------------------------------------------------
# Helper: set current user for a single test
# ---------------------------------------------------------------------------

class _as_user:
    """Context manager — override auth dep for one test block."""

    def __init__(self, user_id: str | None):
        self._uid = user_id

    def __enter__(self):
        app.dependency_overrides[_auth_dep] = lambda: self._uid
        return self

    def __exit__(self, *_):
        app.dependency_overrides[_auth_dep] = lambda: None


# ---------------------------------------------------------------------------
# Tests: island ownership
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_island_sets_owner():
    """Islands created while authenticated carry the user's owner_id."""
    with _as_user("user_alice"):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.post("/api/islands", json={"name": "Alice Island"})
    assert resp.status_code == 201

    async with TestSession() as s:
        result = await s.execute(select(Island))
        islands = result.scalars().all()
    assert len(islands) == 1
    assert islands[0].owner_id == "user_alice"


@pytest.mark.asyncio
async def test_create_island_no_auth_has_no_owner():
    """Unauthenticated island creation → owner_id is None."""
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post("/api/islands", json={"name": "Legacy Island"})
    assert resp.status_code == 201

    async with TestSession() as s:
        result = await s.execute(select(Island))
        island = result.scalars().first()
    assert island is not None
    assert island.owner_id is None


@pytest.mark.asyncio
async def test_list_islands_filtered_by_owner():
    """list_islands returns only the caller's islands (+ unowned legacy ones)."""
    async with TestSession() as s:
        s.add_all([
            Island(id=uuid.uuid4(), name="Alice1", owner_id="user_alice"),
            Island(id=uuid.uuid4(), name="Alice2", owner_id="user_alice"),
            Island(id=uuid.uuid4(), name="Bob1",   owner_id="user_bob"),
            Island(id=uuid.uuid4(), name="Legacy", owner_id=None),
        ])
        await s.commit()

    with _as_user("user_alice"):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get("/api/islands")
    assert resp.status_code == 200
    names = {i["name"] for i in resp.json()}
    assert {"Alice1", "Alice2", "Legacy"} <= names
    assert "Bob1" not in names


@pytest.mark.asyncio
async def test_list_islands_unauth_sees_only_unowned():
    """Unauthenticated callers only see legacy (unowned) islands."""
    async with TestSession() as s:
        s.add_all([
            Island(id=uuid.uuid4(), name="Owned",  owner_id="user_alice"),
            Island(id=uuid.uuid4(), name="Legacy", owner_id=None),
        ])
        await s.commit()

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/api/islands")
    assert resp.status_code == 200
    names = {i["name"] for i in resp.json()}
    assert "Legacy" in names
    assert "Owned" not in names


@pytest.mark.asyncio
async def test_delete_island_forbidden_wrong_user():
    """403 when a different user tries to delete someone else's island."""
    island_id = uuid.uuid4()
    async with TestSession() as s:
        s.add(Island(id=island_id, name="Alice's", owner_id="user_alice"))
        await s.commit()

    with _as_user("user_bob"):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.delete(f"/api/islands/{island_id}")
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_delete_island_owner_succeeds():
    """Owner can delete their own island."""
    island_id = uuid.uuid4()
    async with TestSession() as s:
        s.add(Island(id=island_id, name="Mine", owner_id="user_alice"))
        await s.commit()

    with _as_user("user_alice"):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.delete(f"/api/islands/{island_id}")
    assert resp.status_code == 204


@pytest.mark.asyncio
async def test_delete_unowned_island_always_allowed():
    """Legacy (un-owned) islands can be deleted by any authenticated caller."""
    island_id = uuid.uuid4()
    async with TestSession() as s:
        s.add(Island(id=island_id, name="Legacy", owner_id=None))
        await s.commit()

    with _as_user("user_whoever"):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.delete(f"/api/islands/{island_id}")
    assert resp.status_code == 204


@pytest.mark.asyncio
async def test_get_island_forbidden_wrong_user():
    """403 when fetching an owned island as a different user."""
    island_id = uuid.uuid4()
    async with TestSession() as s:
        s.add(Island(id=island_id, name="Private", owner_id="user_alice"))
        await s.commit()

    with _as_user("user_bob"):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            resp = await client.get(f"/api/islands/{island_id}")
    assert resp.status_code == 403
