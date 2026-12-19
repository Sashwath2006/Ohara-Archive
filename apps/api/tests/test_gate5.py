"""Tests for Gate 5 — Knowledge Graph & Robin Mode.

Tests:
  graph_builder:
    1. extract_triples returns valid structure (mocked LLM)
    2. build_graph deduplicates nodes + edges
    3. empty chunks returns empty graph
  graph router:
    4. POST /{id}/graph → 202 (triggers task)
    5. GET /{id}/graph → 404 when no graph
    6. GET /{id}/graph → 200 when graph exists
  robin router:
    7. POST /{id}/robin → 202 (triggers task)
    8. POST /{id}/robin → 422 on empty topic
    9. GET /{id}/robin → empty list when none
   10. GET /{id}/robin/{rid} → 200 with run details
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from ohara.db.session import get_session
from ohara.main import app

# ── Shared mocks / helpers ────────────────────────────────────────────────────

ISLAND_ID = str(uuid.uuid4())
ISLAND_ID_UUID = uuid.UUID(ISLAND_ID)


def _make_island():
    island = MagicMock()
    island.id = ISLAND_ID_UUID
    island.title = "Test Island"
    return island


def _mock_session_dep():
    """Return an AsyncMock session override."""
    session = AsyncMock(spec=AsyncSession)
    session.get = AsyncMock(return_value=_make_island())
    session.execute = AsyncMock()
    session.add = MagicMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock(
        side_effect=lambda obj: setattr(obj, "id", uuid.uuid4())
    )
    session.commit = AsyncMock()
    return session


# ── graph_builder unit tests ──────────────────────────────────────────────────


FAKE_TRIPLES_RESP = json.dumps({
    "triples": [
        {"a": "One Piece", "rel": "defines", "b": "Grand Line", "chunk_idx": 0},
        {"a": "Robin", "rel": "extends", "b": "Poneglyph", "chunk_idx": 0},
        {"a": "Robin", "rel": "relates_to", "b": "One Piece", "chunk_idx": 1},
    ]
})


def _fake_completion(raw: str):
    """Build a minimal OpenAI completion mock."""
    choice = MagicMock()
    choice.message.content = raw
    resp = MagicMock()
    resp.choices = [choice]
    return resp


class TestGraphBuilder:
    def test_extract_triples_returns_valid(self):
        from ohara.core.graph_builder import extract_triples

        with (
            patch("ohara.core.graph_builder._openai_client") as mock_client_fn,
        ):
            client_mock = MagicMock()
            client_mock.chat.completions.create.return_value = _fake_completion(FAKE_TRIPLES_RESP)
            mock_client_fn.return_value = (client_mock, "gpt-4o-mini")

            triples = extract_triples(["Some text chunk."])

        assert len(triples) == 3
        assert triples[0]["rel"] == "defines"
        for t in triples:
            assert "a" in t and "b" in t and "rel" in t

    def test_extract_triples_empty_chunks(self):
        from ohara.core.graph_builder import extract_triples

        result = extract_triples([])
        assert result == []

    def test_build_graph_deduplicates(self):
        from ohara.core.graph_builder import build_graph

        triples = [
            {"a": "Robin", "rel": "defines", "b": "Poneglyph", "chunk_idx": 0},
            # Duplicate triple — should not appear twice
            {"a": "Robin", "rel": "defines", "b": "Poneglyph", "chunk_idx": 1},
            {"a": "Robin", "rel": "extends", "b": "One Piece", "chunk_idx": 0},
        ]
        graph = build_graph(triples)
        # Robin, Poneglyph, One Piece — 3 unique nodes
        labels = {n["label"] for n in graph["nodes"]}
        assert "Robin" in labels
        assert "Poneglyph" in labels
        assert "One Piece" in labels
        assert len(graph["nodes"]) == 3

        # 2 unique edges (the duplicate is removed)
        assert len(graph["edges"]) == 2

        # Each edge has required fields
        for edge in graph["edges"]:
            assert "id" in edge
            assert "source" in edge
            assert "target" in edge
            assert "label" in edge
            assert "color" in edge


# ── Graph router tests ────────────────────────────────────────────────────────


class TestGraphRouter:
    @pytest.fixture(autouse=True)
    def _override_session(self):
        session = _mock_session_dep()
        app.dependency_overrides[get_session] = lambda: session
        yield session
        app.dependency_overrides.pop(get_session, None)

    @pytest.fixture
    def client(self):
        return TestClient(app, raise_server_exceptions=False)

    def test_trigger_graph_returns_202(self, client, _override_session):
        fake_task = MagicMock()
        fake_task.id = str(uuid.uuid4())

        with patch("ohara.tasks.graph.build_graph_task") as mock_task:
            mock_task.delay.return_value = fake_task
            resp = client.post(f"/api/islands/{ISLAND_ID}/graph")

        assert resp.status_code == 202
        body = resp.json()
        assert body["status"] == "processing"
        assert "task_id" in body

    def test_get_graph_404_when_none(self, client, _override_session):
        # execute returns nothing
        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = None
        _override_session.execute.return_value = result_mock

        resp = client.get(f"/api/islands/{ISLAND_ID}/graph")
        assert resp.status_code == 404

    def test_get_graph_200_when_exists(self, client, _override_session):
        from datetime import datetime

        kg = MagicMock()
        kg.id = uuid.uuid4()
        kg.island_id = ISLAND_ID_UUID
        kg.status = "complete"
        kg.nodes = [{"id": "abc", "label": "Robin", "sources": []}]
        kg.edges = [{"id": "e1", "source": "abc", "target": "def", "label": "defines", "color": "#10b981"}]
        kg.error_message = ""
        kg.created_at = datetime.now(UTC)
        kg.updated_at = datetime.now(UTC)

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = kg
        _override_session.execute.return_value = result_mock

        resp = client.get(f"/api/islands/{ISLAND_ID}/graph")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "complete"
        assert len(body["nodes"]) == 1
        assert body["nodes"][0]["label"] == "Robin"


# ── Robin router tests ────────────────────────────────────────────────────────


class TestRobinRouter:
    @pytest.fixture(autouse=True)
    def _override_session(self):
        session = _mock_session_dep()
        app.dependency_overrides[get_session] = lambda: session
        yield session
        app.dependency_overrides.pop(get_session, None)

    @pytest.fixture
    def client(self):
        return TestClient(app, raise_server_exceptions=False)

    def test_trigger_robin_returns_202(self, client, _override_session):
        fake_task = MagicMock()
        fake_task.id = str(uuid.uuid4())

        with patch("ohara.tasks.research.run_robin_research") as mock_task:
            mock_task.delay.return_value = fake_task
            resp = client.post(
                f"/api/islands/{ISLAND_ID}/robin",
                json={"topic": "Devil Fruits and their powers"},
            )

        assert resp.status_code == 202
        body = resp.json()
        assert body["status"] == "processing"
        assert "robin_id" in body

    def test_trigger_robin_empty_topic_422(self, client, _override_session):
        resp = client.post(
            f"/api/islands/{ISLAND_ID}/robin",
            json={"topic": "   "},
        )
        assert resp.status_code == 422

    def test_get_robin_list_empty(self, client, _override_session):
        result_mock = MagicMock()
        result_mock.scalars.return_value.all.return_value = []
        _override_session.execute.return_value = result_mock

        resp = client.get(f"/api/islands/{ISLAND_ID}/robin")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_get_robin_run_200(self, client, _override_session):
        from datetime import datetime

        robin = MagicMock()
        robin.id = uuid.uuid4()
        robin.island_id = ISLAND_ID_UUID
        robin.topic = "Devil Fruits"
        robin.status = "complete"
        robin.events = [{"type": "complete", "message": "done"}]
        robin.sources_added = 3
        robin.error_message = ""
        robin.created_at = datetime.now(UTC)
        robin.updated_at = datetime.now(UTC)

        result_mock = MagicMock()
        result_mock.scalar_one_or_none.return_value = robin
        _override_session.execute.return_value = result_mock

        robin_id = str(uuid.uuid4())
        resp = client.get(f"/api/islands/{ISLAND_ID}/robin/{robin_id}")
        assert resp.status_code == 200
        body = resp.json()
        assert body["topic"] == "Devil Fruits"
        assert body["sources_added"] == 3
        assert body["events"][0]["type"] == "complete"
