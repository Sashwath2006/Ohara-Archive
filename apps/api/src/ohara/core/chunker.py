"""Hierarchical text chunker — section-aware, token-counted."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import tiktoken

from ohara.ingest.base import RawChunk

_ENCODING = "cl100k_base"  # matches OpenAI embedding / GPT-4 tokenizer

DEFAULT_CHUNK_TOKENS = 512
DEFAULT_OVERLAP_TOKENS = 64


@dataclass
class Chunk:
    """A single chunk ready to be embedded and stored."""

    text: str
    token_count: int
    metadata: dict = field(default_factory=dict)
    # metadata carries all RawChunk metadata + chunk_index + section


def _get_enc() -> tiktoken.Encoding:
    return tiktoken.get_encoding(_ENCODING)


def _split_by_sections(text: str) -> list[tuple[str, str]]:
    """
    Split text at markdown-style headings (# / ## / ###).

    Returns list of (section_title, section_body).
    """
    pattern = re.compile(r"^(#{1,3}\s+.+)$", re.MULTILINE)
    parts: list[tuple[str, str]] = []
    last_heading = ""
    last_end = 0

    for match in pattern.finditer(text):
        body = text[last_end : match.start()].strip()
        if body:
            parts.append((last_heading, body))
        last_heading = match.group(1).lstrip("# ").strip()
        last_end = match.end()

    # Remaining text after last heading
    tail = text[last_end:].strip()
    if tail:
        parts.append((last_heading, tail))

    return parts if parts else [("", text)]


def _token_chunks(
    text: str,
    enc: tiktoken.Encoding,
    chunk_size: int,
    overlap: int,
) -> list[str]:
    """Split a string into overlapping token windows."""
    tokens = enc.encode(text)
    results: list[str] = []
    start = 0
    while start < len(tokens):
        end = min(start + chunk_size, len(tokens))
        results.append(enc.decode(tokens[start:end]))
        if end == len(tokens):
            break
        start += chunk_size - overlap
    return results


def chunk_raw(
    raw: RawChunk,
    chunk_size: int = DEFAULT_CHUNK_TOKENS,
    overlap: int = DEFAULT_OVERLAP_TOKENS,
) -> list[Chunk]:
    """
    Convert one RawChunk into a list of token-bounded Chunks.

    Strategy:
      1. Split the page text at section headings.
      2. Within each section, slide a 512-token window with 64-token overlap.
      3. Merge section heading into the chunk text so the LLM always has context.
    """
    enc = _get_enc()
    chunks: list[Chunk] = []
    global_idx = 0

    for section_title, section_body in _split_by_sections(raw.text):
        prefix = f"[{section_title}]\n" if section_title else ""
        windows = _token_chunks(prefix + section_body, enc, chunk_size, overlap)

        for window in windows:
            token_count = len(enc.encode(window))
            chunks.append(
                Chunk(
                    text=window,
                    token_count=token_count,
                    metadata={
                        **raw.metadata,
                        "section": section_title,
                        "chunk_index": global_idx,
                    },
                )
            )
            global_idx += 1

    return chunks


def chunk_many(
    raws: list[RawChunk],
    chunk_size: int = DEFAULT_CHUNK_TOKENS,
    overlap: int = DEFAULT_OVERLAP_TOKENS,
) -> list[Chunk]:
    """Chunk a list of RawChunks in order with globally sequential chunk_index."""
    result: list[Chunk] = []
    global_offset = 0
    for raw in raws:
        per_raw = chunk_raw(raw, chunk_size, overlap)
        for chunk in per_raw:
            # Re-stamp chunk_index so it is unique across all pages
            chunk.metadata["chunk_index"] = global_offset
            global_offset += 1
        result.extend(per_raw)
    return result
