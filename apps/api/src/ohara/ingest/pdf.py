"""PDF ingest adapter — uses PyMuPDF (fitz)."""

from __future__ import annotations

from pathlib import Path

import fitz  # PyMuPDF

from ohara.ingest.base import RawChunk


def parse_pdf(
    source: str | Path | bytes,
    source_id: str,
) -> list[RawChunk]:
    """
    Extract page-level text from a PDF.

    Args:
        source: File path, Path object, or raw bytes.
        source_id: UUID string for the Source DB row.

    Returns:
        One RawChunk per page (non-empty pages only).
    """
    if isinstance(source, bytes):
        doc = fitz.open(stream=source, filetype="pdf")
    else:
        doc = fitz.open(str(source))

    chunks: list[RawChunk] = []
    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text("text").strip()
        if not text:
            continue
        chunks.append(
            RawChunk(
                text=text,
                metadata={
                    "source_type": "pdf",
                    "source_id": source_id,
                    "page": page_num + 1,
                    "section": "",
                },
            )
        )

    doc.close()
    return chunks
