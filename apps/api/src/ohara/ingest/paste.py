"""Plain-text / paste ingest adapter."""

from __future__ import annotations

from ohara.ingest.base import RawChunk

# Rough characters-per-"page" for pagination metadata
_CHARS_PER_PAGE = 3000


def parse_paste(text: str, source_id: str) -> list[RawChunk]:
    """
    Accept raw text and return as a single RawChunk.

    Args:
        text:      The pasted text content.
        source_id: UUID string for the Source DB row.

    Returns:
        A single RawChunk (or empty list if text is blank).
    """
    text = text.strip()
    if not text:
        return []

    # For very long pastes, split into ~3000-char pages to preserve page metadata
    if len(text) <= _CHARS_PER_PAGE:
        return [
            RawChunk(
                text=text,
                metadata={
                    "source_type": "paste",
                    "source_id": source_id,
                    "page": 1,
                    "section": "",
                },
            )
        ]

    chunks: list[RawChunk] = []
    for i in range(0, len(text), _CHARS_PER_PAGE):
        page_text = text[i : i + _CHARS_PER_PAGE].strip()
        if page_text:
            chunks.append(
                RawChunk(
                    text=page_text,
                    metadata={
                        "source_type": "paste",
                        "source_id": source_id,
                        "page": len(chunks) + 1,
                        "section": "",
                    },
                )
            )
    return chunks
