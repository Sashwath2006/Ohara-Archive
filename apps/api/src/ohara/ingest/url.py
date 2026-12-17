"""URL ingest adapter — uses trafilatura for clean text extraction."""

from __future__ import annotations

import trafilatura

from ohara.ingest.base import RawChunk


def parse_url(url: str, source_id: str) -> list[RawChunk]:
    """
    Download a web page and extract its main text.

    Args:
        url:       The URL to fetch.
        source_id: UUID string for the Source DB row.

    Returns:
        A single RawChunk containing the article text, or empty list on failure.
    """
    downloaded = trafilatura.fetch_url(url)
    if not downloaded:
        return []

    text = trafilatura.extract(
        downloaded,
        include_comments=False,
        include_tables=True,
        no_fallback=False,
    )
    if not text or not text.strip():
        return []

    return [
        RawChunk(
            text=text.strip(),
            metadata={
                "source_type": "url",
                "source_id": source_id,
                "url": url,
                "page": 1,
                "section": "",
            },
        )
    ]
