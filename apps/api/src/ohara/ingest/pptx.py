"""PowerPoint (.pptx) ingest adapter — uses python-pptx."""

from __future__ import annotations

from pathlib import Path

from ohara.ingest.base import RawChunk

_CHARS_PER_SLIDE_GROUP = 3  # group N slides per chunk


def parse_pptx(source: str | Path | bytes, source_id: str) -> list[RawChunk]:
    """
    Extract text from every slide of a .pptx file.

    Slide title + body text are combined per slide; every
    ``_CHARS_PER_SLIDE_GROUP`` slides are merged into one RawChunk so that
    very large decks don't explode chunk counts.

    Args:
        source:    File path, Path object, or raw bytes.
        source_id: UUID string for the Source DB row.

    Returns:
        One RawChunk per slide group (non-empty only).
    """
    from pptx import Presentation  # type: ignore[import-untyped]  # python-pptx; lazy import
    import io

    if isinstance(source, bytes):
        prs = Presentation(io.BytesIO(source))
    else:
        prs = Presentation(str(source))

    slide_texts: list[tuple[int, str, str]] = []  # (slide_num, title, body)
    for idx, slide in enumerate(prs.slides, start=1):
        title = ""
        parts: list[str] = []
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            text = shape.text_frame.text.strip()
            if not text:
                continue
            # Heuristic: title placeholder
            if hasattr(shape, "placeholder_format") and shape.placeholder_format is not None:
                ph_idx = shape.placeholder_format.idx
                if ph_idx == 0:  # 0 = title placeholder
                    title = text
                    continue
            parts.append(text)
        body = " ".join(parts)
        full = f"{title}. {body}" if title and body else (title or body)
        if full.strip():
            slide_texts.append((idx, title, full))

    if not slide_texts:
        return []

    # Group slides
    chunks: list[RawChunk] = []
    for group_start in range(0, len(slide_texts), _CHARS_PER_SLIDE_GROUP):
        group = slide_texts[group_start: group_start + _CHARS_PER_SLIDE_GROUP]
        combined = " ".join(text for _, _, text in group)
        slide_num = group[0][0]
        section = group[0][1] or f"Slide {slide_num}"
        chunks.append(
            RawChunk(
                text=combined,
                metadata={
                    "source_type": "pptx",
                    "source_id": source_id,
                    "page": slide_num,
                    "section": section,
                },
            )
        )

    return chunks
