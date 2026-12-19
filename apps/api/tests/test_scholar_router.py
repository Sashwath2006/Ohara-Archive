"""Tests for Gate 3: Scholar Router — briefing + scroll HTTP endpoints.

Uses FastAPI's dependency_overrides to inject a mock DB session so no real
Postgres or Redis connection is required.
"""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient


# ── App fixture ───────────────────────────────────────────────────────────────


@pytest.fixture
def test_app(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/ohara_test")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
    monkeypatch.setenv("CHROMA_HOST", "localhost")
    monkeypatch.setenv("CHROMA_PORT", "8001")

    from ohara.main import create_app

    return create_app()


@pytest.fixture
def island_id():
    return uuid.uuid4()


@pytest.fixture
def source_id():
    return uuid.uuid4()


def _make_session_override(mock_session):
    """Return an async generator dependency override that yields mock_session."""

    async def _override():
        yield mock_session

    return _override


def _make_mock_session():
    """Create an AsyncMock configured as an async context manager / async session."""
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=False)
    return session


def _make_briefing_orm(island_id, source_id):
    b = MagicMock()
    b.id = uuid.uuid4()
    b.source_id = source_id
    b.island_id = island_id
    b.summary = "A test summary."
    b.key_topics = ["A", "B"]
    b.questions = ["Q1?", "Q2?", "Q3?", "Q4?", "Q5?"]
    b.status = "complete"
    b.error_message = ""
    b.created_at = "2024-01-01T00:00:00Z"
    return b


# ── Briefing endpoints ────────────────────────────────────────────────────────


class TestBriefingEndpoints:
    @pytest.mark.asyncio
    async def test_trigger_briefing_returns_202(self, test_app, island_id, source_id):
        from ohara.db.session import get_session

        island_mock = MagicMock()
        island_mock.id = island_id

        source_mock = MagicMock()
        source_mock.id = source_id
        source_mock.island_id = island_id

        task_mock = MagicMock()
        task_mock.id = "fake-task-id"

        async def fake_get(model, pk):
            if model.__name__ == "Island":
                return island_mock
            if model.__name__ == "Source":
                return source_mock
            return None

        mock_session = _make_mock_session()
        mock_session.get = fake_get
        mock_session.add = MagicMock()
        mock_session.commit = AsyncMock()
        mock_session.refresh = AsyncMock(
            side_effect=lambda obj: setattr(obj, "id", uuid.uuid4())
        )

        test_app.dependency_overrides[get_session] = _make_session_override(mock_session)

        try:
            with patch("ohara.tasks.briefing.generate_briefing") as mock_task:
                mock_task.delay.return_value = task_mock

                async with AsyncClient(
                    transport=ASGITransport(app=test_app), base_url="http://test"
                ) as client:
                    resp = await client.post(
                        f"/api/islands/{island_id}/briefings/{source_id}"
                    )
        finally:
            test_app.dependency_overrides.clear()

        assert resp.status_code == 202

    @pytest.mark.asyncio
    async def test_get_briefing_404_when_missing(self, test_app, island_id, source_id):
        from ohara.db.session import get_session

        island_mock = MagicMock()

        async def fake_get(model, pk):
            return island_mock

        mock_session = _make_mock_session()
        mock_session.get = fake_get
        mock_session.execute = AsyncMock(
            return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None))
        )

        test_app.dependency_overrides[get_session] = _make_session_override(mock_session)

        try:
            async with AsyncClient(
                transport=ASGITransport(app=test_app), base_url="http://test"
            ) as client:
                resp = await client.get(
                    f"/api/islands/{island_id}/briefings/{source_id}"
                )
        finally:
            test_app.dependency_overrides.clear()

        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_list_briefings_returns_list(self, test_app, island_id, source_id):
        from ohara.db.session import get_session

        island_mock = MagicMock()
        briefing = _make_briefing_orm(island_id, source_id)

        async def fake_get(model, pk):
            return island_mock

        mock_session = _make_mock_session()
        mock_session.get = fake_get
        mock_session.execute = AsyncMock(
            return_value=MagicMock(
                scalars=MagicMock(
                    return_value=MagicMock(all=MagicMock(return_value=[briefing]))
                )
            )
        )

        test_app.dependency_overrides[get_session] = _make_session_override(mock_session)

        try:
            async with AsyncClient(
                transport=ASGITransport(app=test_app), base_url="http://test"
            ) as client:
                resp = await client.get(f"/api/islands/{island_id}/briefings")
        finally:
            test_app.dependency_overrides.clear()

        assert resp.status_code == 200
        assert isinstance(resp.json(), list)


# ── Scroll endpoints ──────────────────────────────────────────────────────────


class TestScrollEndpoints:
    @pytest.mark.asyncio
    async def test_trigger_scroll_returns_202(self, test_app, island_id):
        from ohara.db.session import get_session

        island_mock = MagicMock()

        task_mock = MagicMock()
        task_mock.id = "fake-scroll-task"

        async def fake_get(model, pk):
            return island_mock

        mock_session = _make_mock_session()
        mock_session.get = fake_get
        mock_session.add = MagicMock()
        mock_session.commit = AsyncMock()
        mock_session.refresh = AsyncMock(
            side_effect=lambda obj: setattr(obj, "id", uuid.uuid4())
        )

        test_app.dependency_overrides[get_session] = _make_session_override(mock_session)

        try:
            with patch("ohara.tasks.scroll.generate_scroll") as mock_task:
                mock_task.delay.return_value = task_mock

                async with AsyncClient(
                    transport=ASGITransport(app=test_app), base_url="http://test"
                ) as client:
                    resp = await client.post(f"/api/islands/{island_id}/scroll")
        finally:
            test_app.dependency_overrides.clear()

        assert resp.status_code == 202

    @pytest.mark.asyncio
    async def test_get_scroll_404_when_missing(self, test_app, island_id):
        from ohara.db.session import get_session

        island_mock = MagicMock()

        async def fake_get(model, pk):
            return island_mock

        mock_session = _make_mock_session()
        mock_session.get = fake_get
        mock_session.execute = AsyncMock(
            return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=None))
        )

        test_app.dependency_overrides[get_session] = _make_session_override(mock_session)

        try:
            async with AsyncClient(
                transport=ASGITransport(app=test_app), base_url="http://test"
            ) as client:
                resp = await client.get(f"/api/islands/{island_id}/scroll")
        finally:
            test_app.dependency_overrides.clear()

        assert resp.status_code == 404


# ── Export endpoint ───────────────────────────────────────────────────────────


class TestExportEndpoint:
    @pytest.mark.asyncio
    async def test_export_report_returns_markdown(self, test_app, island_id):
        from ohara.db.session import get_session

        island_mock = MagicMock()
        island_mock.name = "Test Island"
        island_mock.description = "A wonderful island."

        async def fake_get(model, pk):
            return island_mock

        empty_scalars = MagicMock(
            scalars=MagicMock(return_value=MagicMock(all=MagicMock(return_value=[])))
        )
        empty_scalar_one = MagicMock(scalar_one_or_none=MagicMock(return_value=None))

        mock_session = _make_mock_session()
        mock_session.get = fake_get
        mock_session.execute = AsyncMock(
            side_effect=[empty_scalars, empty_scalars, empty_scalar_one, empty_scalars]
        )

        test_app.dependency_overrides[get_session] = _make_session_override(mock_session)

        try:
            async with AsyncClient(
                transport=ASGITransport(app=test_app), base_url="http://test"
            ) as client:
                resp = await client.get(f"/api/islands/{island_id}/export/report")
        finally:
            test_app.dependency_overrides.clear()

        assert resp.status_code == 200
        assert "text/markdown" in resp.headers.get("content-type", "")
        assert "Test Island" in resp.text
