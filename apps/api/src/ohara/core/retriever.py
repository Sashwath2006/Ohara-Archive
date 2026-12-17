"""Retriever — wraps ChromaDB ANN search."""

from __future__ import annotations

from typing import Any

from ohara.core import vectorstore as vs
from ohara.core.config import settings


def retrieve(
    island_id: str,
    query_embedding: list[float],
    top_k: int | None = None,
) -> list[dict[str, Any]]:
    """
    Run ANN search and return hits sorted by distance (closest first).

    Args:
        island_id:       Island UUID string.
        query_embedding: Dense vector from the embedder.
        top_k:           Number of candidates before reranking (default from config).

    Returns:
        List of hit dicts: {id, text, metadata, distance}
    """
    if top_k is None:
        top_k = settings.ANN_TOP_K

    hits = vs.query(island_id, query_embedding, top_k=top_k)
    # ChromaDB cosine distance: 0 = identical, 2 = opposite — sort ascending
    hits.sort(key=lambda h: h["distance"])
    return hits
