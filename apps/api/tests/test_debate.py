"""Tests for Gate 4: Scholar's Debate — Celery task + router."""

from __future__ import annotations

import json
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

# ── Fixtures ──────────────────────────────────────────────────────────────────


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
    return str(uuid.uuid4())


@pytest.fixture
def debate_id():
    return str(uuid.uuid4())


def _make_mock_session():
    session = AsyncMock()
    session.__aenter__ = AsyncMock(return_value=session)
    session.__aexit__ = AsyncMock(return_value=False)
    return session


def _make_session_override(mock_session):
    async def _override():
        yield mock_session

    return _override


SAMPLE_SCRIPT = [
    {"speaker": "nami", "text": "Robin, what exactly is in this research island?"},
    {"speaker": "robin", "text": "An excellent question. The island contains materials on the Void Century."},
    {"speaker": "nami", "text": "The Void Century? That sounds dangerous to even study."},
    {"speaker": "robin", "text": "Knowledge itself is never dangerous. Only ignorance is."},
]


# ── Celery task unit tests ─────────────────────────────────────────────────────


class TestGenerateDebateTask:
    def test_task_calls_debater_and_stitcher(self, island_id):
        debate_id_val = str(uuid.uuid4())

        with (
            patch("ohara.tasks.debate._get_session") as mock_get_session,
            patch("ohara.tasks.debate._create_debate_row", return_value=debate_id_val),
            patch("ohara.tasks.debate._update_debate"),
            patch("ohara.tasks.debate._load_island_name", return_value="Ohara Island"),
            patch("ohara.tasks.debate._load_briefings", return_value=[]),
            patch("ohara.tasks.debate._load_scroll", return_value=None),
            patch("ohara.core.debater.generate_debate_script", return_value=SAMPLE_SCRIPT),
            patch("ohara.core.stitcher.stitch_audio", return_value=b"fake_mp3_bytes"),
            patch("ohara.core.stitcher.save_audio", return_value=f"/tmp/{debate_id_val}.mp3"),
        ):
            mock_session = MagicMock()
            mock_session.__enter__ = MagicMock(return_value=mock_session)
            mock_session.__exit__ = MagicMock(return_value=False)
            mock_get_session.return_value = mock_session

            from ohara.tasks.debate import generate_debate

            # Call the underlying function directly (bypass Celery)
            result = generate_debate.run(island_id)

        assert result == {"debate_id": debate_id_val}

    def test_task_marks_error_on_llm_failure(self, island_id):
        debate_id_val = str(uuid.uuid4())

        update_calls = []

        def fake_update(session, debate_id, **fields):
            update_calls.append(fields)

        with (
            patch("ohara.tasks.debate._get_session"),
            patch("ohara.tasks.debate._create_debate_row", return_value=debate_id_val),
            patch("ohara.tasks.debate._update_debate", side_effect=fake_update),
            patch("ohara.tasks.debate._load_island_name", return_value="Test Island"),
            patch("ohara.tasks.debate._load_briefings", return_value=[]),
            patch("ohara.tasks.debate._load_scroll", return_value=None),
            patch(
                "ohara.core.debater.generate_debate_script",
                side_effect=RuntimeError("LLM quota exceeded"),
            ),
            patch(
                "ohara.tasks.debate.generate_debate.retry",
                side_effect=RuntimeError("LLM quota exceeded"),
            ),
        ):
            from ohara.tasks.debate import generate_debate

            with pytest.raises(RuntimeError, match="LLM quota exceeded"):
                generate_debate.run(island_id)

        error_calls = [c for c in update_calls if c.get("status") == "error"]
        assert len(error_calls) >= 1
        assert "LLM quota exceeded" in error_calls[0].get("error_message", "")


# ── Debater unit tests ────────────────────────────────────────────────────────


class TestGenerateDebateScript:
    def test_returns_cleaned_script(self):
        raw_response = json.dumps(SAMPLE_SCRIPT)

        mock_resp = MagicMock()
        mock_resp.choices[0].message.content = raw_response

        with patch("ohara.core.debater.OpenAI") as MockOpenAI:
            client_instance = MagicMock()
            client_instance.chat.completions.create.return_value = mock_resp
            MockOpenAI.return_value = client_instance

            from ohara.core.debater import generate_debate_script

            result = generate_debate_script(
                island_name="Ohara",
                briefings=[{"title": "History", "summary": "...", "key_topics": ["Poneglyphs"]}],
                scroll=None,
                turn_count=4,
            )

        assert len(result) == 4
        assert result[0]["speaker"] == "nami"
        assert result[1]["speaker"] == "robin"

    def test_filters_invalid_turns(self):
        raw = json.dumps([
            {"speaker": "nami", "text": "Valid question?"},
            {"speaker": "unknown", "text": "Invalid speaker"},
            {"speaker": "robin", "text": ""},  # empty text
            {"speaker": "robin", "text": "Valid answer."},
        ])

        mock_resp = MagicMock()
        mock_resp.choices[0].message.content = raw

        with patch("ohara.core.debater.OpenAI") as MockOpenAI:
            client_instance = MagicMock()
            client_instance.chat.completions.create.return_value = mock_resp
            MockOpenAI.return_value = client_instance

            from ohara.core.debater import generate_debate_script

            result = generate_debate_script(
                island_name="Test",
                briefings=[],
                scroll=None,
            )

        # Only "nami" and "robin" with non-empty text pass
        assert all(t["speaker"] in {"robin", "nami"} for t in result)
        assert all(t["text"] for t in result)
        assert len(result) == 2

    def test_handles_wrapped_json(self):
        # LLM sometimes wraps in {"script": [...]}
        raw = json.dumps({"script": SAMPLE_SCRIPT[:2]})

        mock_resp = MagicMock()
        mock_resp.choices[0].message.content = raw

        with patch("ohara.core.debater.OpenAI") as MockOpenAI:
            client_instance = MagicMock()
            client_instance.chat.completions.create.return_value = mock_resp
            MockOpenAI.return_value = client_instance

            from ohara.core.debater import generate_debate_script

            result = generate_debate_script(island_name="Test", briefings=[])

        assert len(result) == 2


# ── Router tests ───────────────────────────────────────────────────────────────


class TestDebateRouter:
    @pytest.mark.asyncio
    async def test_trigger_debate_returns_202(self, test_app, island_id):
        from ohara.db.session import get_session

        island_mock = MagicMock()
        island_mock.id = island_id

        async def fake_get(model, pk):
            return island_mock

        mock_session = _make_mock_session()
        mock_session.get = fake_get

        test_app.dependency_overrides[get_session] = _make_session_override(mock_session)

        try:
            task_mock = MagicMock()
            task_mock.id = "fake-debate-task-id"

            with patch("ohara.tasks.debate.generate_debate") as mock_task:
                mock_task.delay.return_value = task_mock

                async with AsyncClient(
                    transport=ASGITransport(app=test_app), base_url="http://test"
                ) as client:
                    resp = await client.post(f"/api/islands/{island_id}/debate")
        finally:
            test_app.dependency_overrides.clear()

        assert resp.status_code == 202
        body = resp.json()
        assert body["task_id"] == "fake-debate-task-id"
        assert body["status"] == "pending"

    @pytest.mark.asyncio
    async def test_trigger_debate_404_unknown_island(self, test_app, island_id):
        from ohara.db.session import get_session

        async def fake_get(model, pk):
            return None

        mock_session = _make_mock_session()
        mock_session.get = fake_get

        test_app.dependency_overrides[get_session] = _make_session_override(mock_session)

        try:
            async with AsyncClient(
                transport=ASGITransport(app=test_app), base_url="http://test"
            ) as client:
                resp = await client.post(f"/api/islands/{island_id}/debate")
        finally:
            test_app.dependency_overrides.clear()

        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_get_debate_404_when_missing(self, test_app, island_id):
        from ohara.db.session import get_session

        island_mock = MagicMock()

        async def fake_get(model, pk):
            return island_mock

        mock_session = _make_mock_session()
        mock_session.get = fake_get
        mock_session.execute = AsyncMock(
            return_value=MagicMock(fetchone=MagicMock(return_value=None))
        )

        test_app.dependency_overrides[get_session] = _make_session_override(mock_session)

        try:
            async with AsyncClient(
                transport=ASGITransport(app=test_app), base_url="http://test"
            ) as client:
                resp = await client.get(f"/api/islands/{island_id}/debate")
        finally:
            test_app.dependency_overrides.clear()

        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_get_debate_complete_returns_script(self, test_app, island_id, debate_id):
        from ohara.db.session import get_session

        island_mock = MagicMock()

        async def fake_get(model, pk):
            return island_mock

        row = (
            debate_id,
            island_id,
            "complete",
            json.dumps(SAMPLE_SCRIPT),
            None,          # audio_path (file doesn't exist in test)
            "",            # error_message
            "2024-01-01T00:00:00",
        )

        mock_session = _make_mock_session()
        mock_session.get = fake_get
        mock_session.execute = AsyncMock(
            return_value=MagicMock(fetchone=MagicMock(return_value=row))
        )

        test_app.dependency_overrides[get_session] = _make_session_override(mock_session)

        try:
            async with AsyncClient(
                transport=ASGITransport(app=test_app), base_url="http://test"
            ) as client:
                resp = await client.get(f"/api/islands/{island_id}/debate")
        finally:
            test_app.dependency_overrides.clear()

        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "complete"
        assert len(body["script"]) == 4
        assert body["script"][0]["speaker"] == "nami"
        assert body["script"][1]["speaker"] == "robin"
