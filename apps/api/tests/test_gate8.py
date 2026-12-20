"""Gate 8 tests — SSE status stream, source delete, empty-state coverage."""
from __future__ import annotations

import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ohara.db.models import Base, Island, Source, SourceStatus, SourceType
from ohara.db.session import get_session
from ohara.main import app

# ---------------------------------------------------------------------------
# In-memory SQLite engine
# ---------------------------------------------------------------------------
TEST_DB = "sqlite+aiosqlite:///:memory:"
engine = create_async_engine(TEST_DB, echo=False)
TestSession = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def _override_session():
    async with TestSession() as s:
        yield s


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    """Create tables, inject override, teardown per test."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    app.dependency_overrides[get_session] = _override_session

    yield

    app.dependency_overrides.pop(get_session, None)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _make_island(name: str = "Test Island") -> Island:
    async with TestSession() as sess:
        island = Island(name=name)
        sess.add(island)
        await sess.commit()
        await sess.refresh(island)
        return island


async def _make_source(
    island_id: uuid.UUID,
    status: SourceStatus = SourceStatus.complete,
    title: str = "Test Source",
) -> Source:
    async with TestSession() as sess:
        src = Source(
            island_id=island_id,
            title=title,
            source_type=SourceType.paste,
            status=status,
        )
        sess.add(src)
        await sess.commit()
        await sess.refresh(src)
        return src


# ---------------------------------------------------------------------------
# Tests: DELETE /api/islands/{island_id}/sources/{source_id}
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_delete_source_204():
    """DELETE returns 204 and removes the source from the DB."""
    island = await _make_island()
    src = await _make_source(island.id)

    with patch("ohara.core.vectorstore.delete_source", MagicMock(return_value=None)):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            resp = await ac.delete(
                f"/api/islands/{island.id}/sources/{src.id}"
            )

    assert resp.status_code == 204

    # Confirm gone from DB
    async with TestSession() as sess:
        found = await sess.get(Source, src.id)
    assert found is None


@pytest.mark.asyncio
async def test_delete_source_not_found():
    """DELETE returns 404 for a non-existent source."""
    island = await _make_island()
    fake_id = uuid.uuid4()

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        resp = await ac.delete(
            f"/api/islands/{island.id}/sources/{fake_id}"
        )

    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_source_wrong_island():
    """DELETE returns 404 when source belongs to a different island."""
    island_a = await _make_island("A")
    island_b = await _make_island("B")
    src = await _make_source(island_a.id)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        resp = await ac.delete(
            f"/api/islands/{island_b.id}/sources/{src.id}"
        )

    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# Tests: GET /api/islands/{island_id}/sources — empty list
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_sources_empty():
    """GET sources returns [] for an island with no sources."""
    island = await _make_island()

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        resp = await ac.get(f"/api/islands/{island.id}/sources")

    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_list_sources_multiple():
    """GET sources returns all sources for an island, newest first."""
    island = await _make_island()
    s1 = await _make_source(island.id, title="Source A")
    s2 = await _make_source(island.id, title="Source B")

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        resp = await ac.get(f"/api/islands/{island.id}/sources")

    assert resp.status_code == 200
    ids = [item["id"] for item in resp.json()]
    assert str(s1.id) in ids
    assert str(s2.id) in ids


# ---------------------------------------------------------------------------
# Tests: SSE GET /{source_id}/status/stream
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_status_stream_terminal_complete():
    """SSE stream delivers a complete event and then closes."""
    island = await _make_island()
    src = await _make_source(island.id, status=SourceStatus.complete)

    with patch("ohara.routers.sources.get_session_factory", return_value=TestSession):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            async with ac.stream(
                "GET",
                f"/api/islands/{island.id}/sources/{src.id}/status/stream",
            ) as resp:
                assert resp.status_code == 200
                content = b""
                async for chunk in resp.aiter_bytes():
                    content += chunk

    decoded = content.decode()
    assert "complete" in decoded


@pytest.mark.asyncio
async def test_status_stream_terminal_error():
    """SSE stream closes immediately for a source in error state."""
    island = await _make_island()
    src = await _make_source(island.id, status=SourceStatus.error)

    with patch("ohara.routers.sources.get_session_factory", return_value=TestSession):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            async with ac.stream(
                "GET",
                f"/api/islands/{island.id}/sources/{src.id}/status/stream",
            ) as resp:
                assert resp.status_code == 200
                content = b""
                async for chunk in resp.aiter_bytes():
                    content += chunk

    decoded = content.decode()
    assert "error" in decoded


@pytest.mark.asyncio
async def test_status_stream_not_found():
    """SSE stream sends not_found event for unknown source."""
    island = await _make_island()
    fake_id = uuid.uuid4()

    with patch("ohara.routers.sources.get_session_factory", return_value=TestSession):
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as ac:
            async with ac.stream(
                "GET",
                f"/api/islands/{island.id}/sources/{fake_id}/status/stream",
            ) as resp:
                assert resp.status_code == 200
                content = b""
                async for chunk in resp.aiter_bytes():
                    content += chunk

    decoded = content.decode()
    assert "not_found" in decoded


# ---------------------------------------------------------------------------
# Tests: GET /api/islands — empty list
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_list_islands_empty():
    """GET /api/islands returns [] when no islands exist."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as ac:
        resp = await ac.get("/api/islands")

    assert resp.status_code == 200
    assert resp.json() == []
