"""Shared data structures for ingest adapters."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class RawChunk:
    """A contiguous slice of text extracted from a source."""

    text: str
    metadata: dict = field(default_factory=dict)
    # metadata keys used downstream:
    #   source_type: str   — "pdf" | "url" | "youtube" | "paste"
    #   source_id:   str   — UUID of the Source DB row
    #   page:        int   — PDF page number (1-based)
    #   section:     str   — heading / section title if extractable
    #   url:         str   — for URL / YT sources
    #   timestamp_s: float — YT timestamp in seconds
