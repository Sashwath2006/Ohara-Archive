"""Gate 10 tests — search & filter params on list_sources."""
from __future__ import annotations

import uuid
from unittest.mock import MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ohara.db.models import Base, Island, Source, SourceStatus, SourceType
from ohara.db.session import get_session
from ohara.main import app

# ---------------------------------------------------------------------------
# In-memory SQLite engine — same pattern as other gates
# ---------------------------------------------------------------------------
TEST_DB = "sqlite+aiosqlite:///:memory:"
engine = create_async_engine(TEST_DB, echo=False)
TestSession = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def _override_session():
    async with TestSession() as s:
        yield s


@pytest_asyncio.fixture(autouse=True)
async def setup_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    app.dependency_overrides[get_session] = _override_session
    yield
    app.dependency_overrides.pop(get_session, None)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def async_client():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client


@pytest_asyncio.fixture
async def db_island() -> str:
    async with TestSession() as sess:
        island = Island(name="Raftel")
        sess.add(island)
        await sess.commit()
        await sess.refresh(island)
        return str(island.id)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

async def _add_source(
    island_id: str,
    title: str,
    source_type: SourceType = SourceType.url,
    status: SourceStatus = SourceStatus.complete,
) -> str:
    async with TestSession() as sess:
        src = Source(
            island_id=uuid.UUID(island_id),
            title=title,
            source_type=source_type,
            status=status,
            location="https://example.com",
            task_id="",
            error_message="",
        )
        sess.add(src)
        await sess.commit()
        await sess.refresh(src)
        return str(src.id)


# ---------------------------------------------------------------------------
# Tests — GET /api/islands/{id}/sources with q / status / source_type
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_list_sources_no_filter_returns_all(
    async_client: AsyncClient, db_island: str
):
    """Without any params all sources are returned."""
    with patch("ohara.routers.sources.ingest_source") as m:
        m.delay = MagicMock(return_value=MagicMock(id="t1"))
        await _add_source(db_island, "Robin's history")
        await _add_source(db_island, "Nami weather notes")

    resp = await async_client.get(f"/api/islands/{db_island}/sources")
    assert resp.status_code == 200
    assert len(resp.json()) == 2


@pytest.mark.asyncio
async def test_list_sources_q_matches_title(
    async_client: AsyncClient, db_island: str
):
    """q= param returns only sources whose title contains the substring (case-insensitive)."""
    await _add_source(db_island, "Robin's history")
    await _add_source(db_island, "Nami weather notes")

    resp = await async_client.get(f"/api/islands/{db_island}/sources?q=robin")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert "robin" in data[0]["title"].lower()


@pytest.mark.asyncio
async def test_list_sources_q_case_insensitive(
    async_client: AsyncClient, db_island: str
):
    await _add_source(db_island, "Robin's history")
    resp = await async_client.get(f"/api/islands/{db_island}/sources?q=ROBIN")
    assert resp.status_code == 200
    assert len(resp.json()) == 1


@pytest.mark.asyncio
async def test_list_sources_q_no_match_returns_empty(
    async_client: AsyncClient, db_island: str
):
    await _add_source(db_island, "Robin's history")
    resp = await async_client.get(f"/api/islands/{db_island}/sources?q=zorro")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_list_sources_status_filter(
    async_client: AsyncClient, db_island: str
):
    """status= param returns only matching sources."""
    await _add_source(db_island, "Ready doc", status=SourceStatus.complete)
    await _add_source(db_island, "Broken doc", status=SourceStatus.error)

    resp = await async_client.get(f"/api/islands/{db_island}/sources?status=complete")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["status"] == "complete"


@pytest.mark.asyncio
async def test_list_sources_source_type_filter(
    async_client: AsyncClient, db_island: str
):
    """source_type= param returns only matching sources."""
    await _add_source(db_island, "A PDF", source_type=SourceType.pdf)
    await _add_source(db_island, "A URL", source_type=SourceType.url)

    resp = await async_client.get(f"/api/islands/{db_island}/sources?source_type=pdf")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["source_type"] == "pdf"


@pytest.mark.asyncio
async def test_list_sources_combined_filters(
    async_client: AsyncClient, db_island: str
):
    """Combined q + status + source_type narrows down correctly."""
    await _add_source(db_island, "Robin PDF", source_type=SourceType.pdf, status=SourceStatus.complete)
    await _add_source(db_island, "Robin URL", source_type=SourceType.url, status=SourceStatus.complete)
    await _add_source(db_island, "Nami PDF",  source_type=SourceType.pdf, status=SourceStatus.complete)

    resp = await async_client.get(
        f"/api/islands/{db_island}/sources?q=robin&source_type=pdf&status=complete"
    )
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert "robin" in data[0]["title"].lower()
    assert data[0]["source_type"] == "pdf"


@pytest.mark.asyncio
async def test_list_sources_invalid_status_422(async_client: AsyncClient, db_island: str):
    """An invalid status value should return 422 Unprocessable Entity."""
    resp = await async_client.get(f"/api/islands/{db_island}/sources?status=not_valid")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_list_sources_invalid_source_type_422(async_client: AsyncClient, db_island: str):
    """An invalid source_type value should return 422 Unprocessable Entity."""
    resp = await async_client.get(f"/api/islands/{db_island}/sources?source_type=zip")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_list_sources_empty_q_returns_all(
    async_client: AsyncClient, db_island: str
):
    """An empty q= string should behave as no filter (returns all)."""
    await _add_source(db_island, "Robin's history")
    await _add_source(db_island, "Nami weather notes")

    resp = await async_client.get(f"/api/islands/{db_island}/sources?q=")
    assert resp.status_code == 200
    assert len(resp.json()) == 2
