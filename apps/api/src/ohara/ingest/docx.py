"""Word document (.docx) ingest adapter — uses python-docx."""

from __future__ import annotations

from pathlib import Path

from ohara.ingest.base import RawChunk

_CHARS_PER_PAGE = 3000  # logical "page" size for metadata


def parse_docx(source: str | Path | bytes, source_id: str) -> list[RawChunk]:
    """
    Extract paragraph text from a .docx file.

    Paragraphs are grouped into ~3 000-character pages so that downstream
    chunking and citation metadata remain useful.

    Args:
        source:    File path, Path object, or raw bytes.
        source_id: UUID string for the Source DB row.

    Returns:
        One RawChunk per logical page (non-empty only).
    """
    from docx import Document  # type: ignore[import-untyped]  # python-docx; lazy import keeps startup fast
    import io

    if isinstance(source, bytes):
        doc = Document(io.BytesIO(source))
    else:
        doc = Document(str(source))

    # Collect all paragraph texts, preserving heading hierarchy as section info
    sections: list[tuple[str, str]] = []  # (section_heading, text)
    current_heading = ""
    for para in doc.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name or "").lower()
        if "heading" in style:
            current_heading = text
            continue
        sections.append((current_heading, text))

    if not sections:
        return []

    # Group into ~_CHARS_PER_PAGE logical pages
    chunks: list[RawChunk] = []
    page_texts: list[str] = []
    page_section = sections[0][0] if sections else ""
    page_len = 0
    page_num = 1

    def _flush(texts: list[str], section: str, pnum: int) -> RawChunk:
        return RawChunk(
            text=" ".join(texts),
            metadata={
                "source_type": "docx",
                "source_id": source_id,
                "page": pnum,
                "section": section,
            },
        )

    for heading, text in sections:
        if page_len + len(text) > _CHARS_PER_PAGE and page_texts:
            chunks.append(_flush(page_texts, page_section, page_num))
            page_texts = []
            page_section = heading
            page_len = 0
            page_num += 1
        page_texts.append(text)
        page_len += len(text) + 1

    if page_texts:
        chunks.append(_flush(page_texts, page_section, page_num))

    return chunks
