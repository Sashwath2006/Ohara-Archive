"""YouTube transcript ingest adapter — youtube-transcript-api v1.x."""

from __future__ import annotations

import re

from ohara.ingest.base import RawChunk

# Group transcript segments into this many seconds per chunk
_SEGMENT_WINDOW_S = 60.0


def _extract_video_id(url: str) -> str:
    """Pull the 11-char video ID from any youtube.com / youtu.be URL."""
    patterns = [
        r"(?:v=|/v/|youtu\.be/|/embed/)([A-Za-z0-9_-]{11})",
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    # Assume bare video ID passed directly
    return url


def parse_youtube(url: str, source_id: str) -> list[RawChunk]:
    """
    Fetch the auto-generated or manual transcript and return time-windowed chunks.

    Uses youtube-transcript-api v1.x (instance-based .fetch() API).

    Args:
        url:       YouTube video URL or bare video ID.
        source_id: UUID string for the Source DB row.

    Returns:
        One RawChunk per ~60-second window.
    """
    from youtube_transcript_api import YouTubeTranscriptApi

    video_id = _extract_video_id(url)
    api = YouTubeTranscriptApi()

    try:
        fetched = api.fetch(video_id)
        snippets = list(fetched)
    except Exception:
        # Try any available language as fallback
        try:
            transcript_list = api.list(video_id)
            t = next(iter(transcript_list))
            snippets = list(t.fetch())
        except Exception:
            return []

    # Group snippets into ~60-second windows
    chunks: list[RawChunk] = []
    window_texts: list[str] = []
    window_start = 0.0

    for snippet in snippets:
        start: float = snippet.start
        text: str = snippet.text.replace("\n", " ").strip()
        if not window_texts:
            window_start = start
        window_texts.append(text)

        if start - window_start >= _SEGMENT_WINDOW_S:
            chunks.append(
                RawChunk(
                    text=" ".join(window_texts),
                    metadata={
                        "source_type": "youtube",
                        "source_id": source_id,
                        "url": url,
                        "timestamp_s": window_start,
                        "page": len(chunks) + 1,
                        "section": f"{int(window_start // 60)}m{int(window_start % 60):02d}s",
                    },
                )
            )
            window_texts = []

    # Flush remaining
    if window_texts:
        chunks.append(
            RawChunk(
                text=" ".join(window_texts),
                metadata={
                    "source_type": "youtube",
                    "source_id": source_id,
                    "url": url,
                    "timestamp_s": window_start,
                    "page": len(chunks) + 1,
                    "section": f"{int(window_start // 60)}m{int(window_start % 60):02d}s",
                },
            )
        )

    return chunks
