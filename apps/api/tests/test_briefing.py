"""Tests for Gate 3: Smart Briefing (generate_briefing task + scholar router briefing endpoints)."""

from __future__ import annotations

import json
import uuid
from unittest.mock import MagicMock, patch

import pytest

# ── Core LLM unit tests ────────────────────────────────────────────────────────


class TestBrieferLLM:
    """Unit-test the generate_briefing() core function with a mocked OpenAI client."""

    @pytest.fixture
    def mock_openai(self, monkeypatch):
        """Patch openai.OpenAI to return a canned response."""
        fake_completion = MagicMock()
        fake_completion.choices[0].message.content = json.dumps(
            {
                "summary": "This source covers three main topics in depth.",
                "key_topics": ["Alpha", "Beta", "Gamma", "Delta", "Epsilon"],
                "questions": [
                    "What is Alpha?",
                    "How does Beta relate to Gamma?",
                    "Define Epsilon.",
                    "Compare Delta and Epsilon.",
                    "Why is Alpha important?",
                ],
            }
        )
        client_mock = MagicMock()
        client_mock.chat.completions.create.return_value = fake_completion

        openai_class_mock = MagicMock(return_value=client_mock)
        monkeypatch.setattr("openai.OpenAI", openai_class_mock)
        return client_mock

    def test_briefing_returns_expected_keys(self, mock_openai, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/ohara_test")

        from ohara.core.briefer import generate_briefing

        result = generate_briefing(title="Chapter 1", chunks=["chunk one", "chunk two"])

        assert "summary" in result
        assert "key_topics" in result
        assert "questions" in result

    def test_briefing_summary_is_string(self, mock_openai, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/ohara_test")

        from ohara.core.briefer import generate_briefing

        result = generate_briefing(title="Test", chunks=["a", "b", "c"])
        assert isinstance(result["summary"], str)
        assert len(result["summary"]) > 0

    def test_briefing_topics_are_list_of_str(self, mock_openai, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/ohara_test")

        from ohara.core.briefer import generate_briefing

        result = generate_briefing(title="Test", chunks=["x"] * 5)
        assert isinstance(result["key_topics"], list)
        assert all(isinstance(t, str) for t in result["key_topics"])

    def test_briefing_exactly_five_questions(self, mock_openai, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/ohara_test")

        from ohara.core.briefer import generate_briefing

        result = generate_briefing(title="Test", chunks=["x"])
        assert len(result["questions"]) == 5

    def test_chunks_capped_at_20(self, mock_openai, monkeypatch):
        """The LLM call should only receive up to 20 chunks."""
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/ohara_test")

        from ohara.core.briefer import generate_briefing

        generate_briefing(title="Big Source", chunks=["chunk"] * 50)
        call_args = mock_openai.chat.completions.create.call_args
        user_msg = call_args.kwargs["messages"][-1]["content"]
        # 20 chunks joined by "---\n\n" = 20 occurrences of "chunk"
        assert user_msg.count("chunk") == 20


# ── Scroll LLM unit tests ──────────────────────────────────────────────────────


class TestScrollerLLM:
    @pytest.fixture
    def mock_openai_scroll(self, monkeypatch):
        fake_completion = MagicMock()
        fake_completion.choices[0].message.content = json.dumps(
            {
                "faqs": [
                    {"question": f"Q{i}?", "answer": f"A{i}.", "citation_text": f"quote {i}"}
                    for i in range(10)
                ],
                "glossary": [
                    {"term": f"Term{i}", "definition": f"Def{i}.", "citation_text": ""}
                    for i in range(8)
                ],
                "timeline": [
                    {"date": "2000", "event": "Something happened", "citation_text": ""}
                ],
                "key_facts": [
                    {"fact": f"Fact {i}", "citation_text": f"ctx {i}"} for i in range(10)
                ],
            }
        )
        client_mock = MagicMock()
        client_mock.chat.completions.create.return_value = fake_completion

        openai_class_mock = MagicMock(return_value=client_mock)
        monkeypatch.setattr("openai.OpenAI", openai_class_mock)
        return client_mock

    def test_scroll_returns_all_sections(self, mock_openai_scroll, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/ohara_test")

        from ohara.core.briefer import generate_scroll

        result = generate_scroll(chunks=["island content"] * 5)

        for key in ("faqs", "glossary", "timeline", "key_facts"):
            assert key in result
            assert isinstance(result[key], list)

    def test_scroll_faqs_non_empty(self, mock_openai_scroll, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/ohara_test")

        from ohara.core.briefer import generate_scroll

        result = generate_scroll(chunks=["a"] * 3)
        assert len(result["faqs"]) == 10

    def test_scroll_key_facts_non_empty(self, mock_openai_scroll, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/ohara_test")

        from ohara.core.briefer import generate_scroll

        result = generate_scroll(chunks=["b"] * 3)
        assert len(result["key_facts"]) == 10

    def test_scroll_chunks_capped_at_60(self, mock_openai_scroll, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/ohara_test")

        from ohara.core.briefer import generate_scroll

        generate_scroll(chunks=["chunk"] * 100)
        call_args = mock_openai_scroll.chat.completions.create.call_args
        user_msg = call_args.kwargs["messages"][-1]["content"]
        assert user_msg.count("chunk") == 60


# ── Celery task unit tests ────────────────────────────────────────────────────


class TestGenerateBriefingTask:
    """Test the Celery task with DB and ChromaDB mocked out."""

    def test_task_creates_briefing_row_on_success(self, monkeypatch):
        monkeypatch.setenv("OPENAI_API_KEY", "test-key")
        monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@localhost/ohara_test")
        monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")

        briefing_id = str(uuid.uuid4())

        # Mock DB interactions
        mock_session = MagicMock()
        mock_session.__enter__ = MagicMock(return_value=mock_session)
        mock_session.__exit__ = MagicMock(return_value=False)
        mock_session.execute.return_value.scalar_one.return_value = briefing_id

        with (
            patch(
                "ohara.tasks.briefing._get_session", return_value=mock_session
            ),
            patch(
                "ohara.tasks.briefing._get_source_chunks",
                return_value=("Test Source", ["chunk one", "chunk two"]),
            ),
            patch(
                "ohara.core.briefer.generate_briefing",
                return_value={
                    "summary": "A summary.",
                    "key_topics": ["A", "B"],
                    "questions": ["Q1?", "Q2?", "Q3?", "Q4?", "Q5?"],
                },
            ),
        ):
            from ohara.tasks.briefing import generate_briefing as celery_task

            # Call underlying function directly (bypass Celery)
            # The task is a bound method; we simulate it with the helper
            mock_self = MagicMock()
            mock_self.request.id = "fake-task-id"

            # Patch _create_briefing_row and _update_briefing
            with (
                patch(
                    "ohara.tasks.briefing._create_briefing_row",
                    return_value=briefing_id,
                ),
                patch("ohara.tasks.briefing._update_briefing"),
            ):
                # We can't call celery_task() directly in tests without a broker,
                # so we test the callable's body by calling run()
                result = celery_task.run(
                    source_id=str(uuid.uuid4()),
                    island_id=str(uuid.uuid4()),
                )

            assert result == {"briefing_id": briefing_id}
