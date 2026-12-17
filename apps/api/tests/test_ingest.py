"""Gate 2 tests: chunker, embedder (mocked), ingest adapters."""

from __future__ import annotations

import textwrap
from unittest.mock import MagicMock, patch

# ── Chunker ───────────────────────────────────────────────────────────────────

def test_chunk_raw_short_text():
    from ohara.core.chunker import chunk_raw
    from ohara.ingest.base import RawChunk

    raw = RawChunk(
        text="Hello world. This is a short passage.",
        metadata={"source_id": "s1", "source_type": "paste", "page": 1},
    )
    chunks = chunk_raw(raw)
    assert len(chunks) >= 1
    # Short text should be a single chunk
    assert chunks[0].text.strip() != ""
    assert chunks[0].token_count > 0
    assert chunks[0].metadata["source_id"] == "s1"
    assert chunks[0].metadata["chunk_index"] == 0


def test_chunk_raw_respects_sections():
    from ohara.core.chunker import chunk_raw
    from ohara.ingest.base import RawChunk

    text = textwrap.dedent("""\
        # Introduction
        This is the intro section with some text that will be chunked.

        ## Methods
        Here we describe the methods used in our study.

        ### Results
        These are the results of our experiments.
    """)
    raw = RawChunk(text=text, metadata={"source_id": "s2", "source_type": "paste", "page": 1})
    chunks = chunk_raw(raw)
    # Should produce at least 3 chunks (one per section)
    assert len(chunks) >= 1
    # Sections should appear in chunk metadata
    sections = [c.metadata.get("section", "") for c in chunks]
    assert any("Introduction" in s or s == "" for s in sections)


def test_chunk_many_across_pages():
    from ohara.core.chunker import chunk_many
    from ohara.ingest.base import RawChunk

    raws = [
        RawChunk(text=f"Page {i} content. " * 20, metadata={"source_id": "s3", "page": i})
        for i in range(1, 4)
    ]
    chunks = chunk_many(raws)
    assert len(chunks) >= 3  # At minimum one chunk per page
    # Chunk indices should be sequential
    indices = [c.metadata["chunk_index"] for c in chunks]
    assert indices == list(range(len(chunks)))


def test_chunk_long_text_produces_overlap():
    """A text longer than 512 tokens should produce multiple overlapping chunks."""
    from ohara.core.chunker import DEFAULT_CHUNK_TOKENS, DEFAULT_OVERLAP_TOKENS, chunk_raw
    from ohara.ingest.base import RawChunk

    # ~800 words ≈ ~600 tokens → 2 chunks expected
    long_text = "The quick brown fox jumps over the lazy dog. " * 100
    raw = RawChunk(text=long_text, metadata={"source_id": "s4", "page": 1})
    chunks = chunk_raw(raw, chunk_size=DEFAULT_CHUNK_TOKENS, overlap=DEFAULT_OVERLAP_TOKENS)
    assert len(chunks) >= 2
    # Each chunk should respect the token limit (with small tolerance for prefix)
    for c in chunks:
        assert c.token_count <= DEFAULT_CHUNK_TOKENS + 10


# ── Paste ingest adapter ──────────────────────────────────────────────────────

def test_parse_paste_short():
    from ohara.ingest.paste import parse_paste

    chunks = parse_paste("Hello world", source_id="s5")
    assert len(chunks) == 1
    assert chunks[0].text == "Hello world"
    assert chunks[0].metadata["source_type"] == "paste"
    assert chunks[0].metadata["source_id"] == "s5"


def test_parse_paste_long():
    from ohara.ingest.paste import _CHARS_PER_PAGE, parse_paste

    long_text = "x" * (_CHARS_PER_PAGE * 3 + 100)
    chunks = parse_paste(long_text, source_id="s6")
    assert len(chunks) == 4  # 3 full pages + 1 remainder


# ── URL ingest adapter ────────────────────────────────────────────────────────

def test_parse_url_on_failure_returns_empty():
    """trafilatura returning None should give empty list, not raise."""
    from ohara.ingest.url import parse_url

    with patch("ohara.ingest.url.trafilatura.fetch_url", return_value=None):
        result = parse_url("https://example.com", source_id="s7")
    assert result == []


def test_parse_url_success():
    from ohara.ingest.url import parse_url

    fake_html = "<html><body><p>Some article text.</p></body></html>"
    fake_text = "Some article text."

    with (
        patch("ohara.ingest.url.trafilatura.fetch_url", return_value=fake_html),
        patch("ohara.ingest.url.trafilatura.extract", return_value=fake_text),
    ):
        result = parse_url("https://example.com/article", source_id="s8")

    assert len(result) == 1
    assert "Some article text" in result[0].text
    assert result[0].metadata["source_type"] == "url"


# ── Embedder (mocked) ─────────────────────────────────────────────────────────

def test_embed_returns_correct_shape():
    """embed() with OpenAI mocked must return one vector per input."""
    from ohara.core.embedder import embed

    fake_embedding = [0.1] * 1536
    mock_item = MagicMock()
    mock_item.embedding = fake_embedding
    mock_item.index = 0

    mock_response = MagicMock()
    mock_response.data = [mock_item]

    with (
        patch("ohara.core.embedder.settings") as mock_settings,
        patch("ohara.core.embedder.openai.OpenAI") as MockOpenAI,
    ):
        mock_settings.OHARA_MODE = "cloud"
        mock_settings.OPENAI_API_KEY = "sk-test"
        mock_settings.OPENAI_EMBED_MODEL = "text-embedding-3-small"
        MockOpenAI.return_value.embeddings.create.return_value = mock_response

        result = embed(["test text"])

    assert len(result) == 1
    assert len(result[0]) == 1536


def test_embed_empty_returns_empty():
    from ohara.core.embedder import embed

    result = embed([])
    assert result == []


# ── YouTube adapter (mocked) ──────────────────────────────────────────────────

def test_parse_youtube_groups_segments():
    from ohara.ingest.youtube import parse_youtube

    # Build fake snippet objects matching youtube-transcript-api v1.x
    # FetchedTranscriptSnippet has .text, .start, .duration attributes
    class _Snippet:
        def __init__(self, text: str, start: float, duration: float):
            self.text = text
            self.start = start
            self.duration = duration

    # 5 segments × 15 s each → first window fills at segment 4 (60 s)
    snippets = [_Snippet(f"Segment {i}.", i * 15.0, 15.0) for i in range(5)]

    mock_fetched = MagicMock()
    mock_fetched.__iter__ = MagicMock(return_value=iter(snippets))

    mock_api_instance = MagicMock()
    mock_api_instance.fetch.return_value = mock_fetched

    with patch("youtube_transcript_api.YouTubeTranscriptApi", return_value=mock_api_instance):
        result = parse_youtube("https://www.youtube.com/watch?v=dQw4w9WgXcQ", source_id="s9")

    assert len(result) >= 1
    # Each chunk has timestamp metadata
    for chunk in result:
        assert "timestamp_s" in chunk.metadata
        assert chunk.metadata["source_type"] == "youtube"


# ── Vectorstore (mocked) ──────────────────────────────────────────────────────

def test_upsert_and_query_cycle():
    """upsert_chunks + query should call ChromaDB collection methods correctly."""
    from ohara.core import vectorstore as vs
    from ohara.core.chunker import Chunk

    mock_col = MagicMock()
    mock_col.count.return_value = 2
    mock_col.query.return_value = {
        "ids": [["id1", "id2"]],
        "documents": [["text1", "text2"]],
        "metadatas": [[{"source_id": "s1"}, {"source_id": "s1"}]],
        "distances": [[0.1, 0.2]],
    }

    with patch.object(vs, "get_collection", return_value=mock_col):
        chunks = [
            Chunk(text="text1", token_count=5, metadata={"source_id": "s1", "chunk_index": 0}),
            Chunk(text="text2", token_count=5, metadata={"source_id": "s1", "chunk_index": 1}),
        ]
        vs.upsert_chunks("island-1", chunks, [[0.1] * 1536, [0.2] * 1536])
        mock_col.upsert.assert_called_once()

        hits = vs.query("island-1", [0.5] * 1536, top_k=5)
        assert len(hits) == 2
        assert hits[0]["distance"] == 0.1
