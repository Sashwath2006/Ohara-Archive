"""Cross-encoder reranker — BAAI/bge-reranker-v2-m3 (lazy-loaded)."""

from __future__ import annotations

import threading
from typing import Any

import structlog

from ohara.core.config import settings

log = structlog.get_logger(__name__)

_model = None
_lock = threading.Lock()

_MODEL_NAME = "BAAI/bge-reranker-v2-m3"


def _get_model():
    """Lazy-load the cross-encoder model (downloads ~560 MB on first use)."""
    global _model
    if _model is not None:
        return _model

    with _lock:
        if _model is not None:  # double-check
            return _model
        try:
            from sentence_transformers import CrossEncoder

            log.info("reranker.loading", model=_MODEL_NAME)
            _model = CrossEncoder(_MODEL_NAME)
            log.info("reranker.ready", model=_MODEL_NAME)
        except Exception as exc:
            log.warning("reranker.unavailable", error=str(exc))
            _model = None
    return _model


def rerank(
    query: str,
    hits: list[dict[str, Any]],
    top_n: int | None = None,
) -> list[dict[str, Any]]:
    """
    Rerank ANN hits with the cross-encoder.

    If the model is unavailable (not installed / download failed),
    falls back to returning the first top_n hits by ANN score.

    Args:
        query:  The user's question string.
        hits:   ANN hits from retriever.retrieve().
        top_n:  How many to keep (default from config).

    Returns:
        top_n hits sorted by reranker score (highest first), each hit gets
        an extra "rerank_score" key.
    """
    if top_n is None:
        top_n = settings.RERANK_TOP_K

    if not hits:
        return hits

    model = _get_model()

    if model is None:
        # Graceful degradation: return top-N by ANN distance
        log.warning("reranker.fallback", reason="model_unavailable", top_n=top_n)
        return hits[:top_n]

    pairs = [(query, h["text"]) for h in hits]
    scores = model.predict(pairs, show_progress_bar=False).tolist()

    ranked = sorted(
        zip(hits, scores),
        key=lambda x: x[1],
        reverse=True,
    )
    result = []
    for hit, score in ranked[:top_n]:
        result.append({**hit, "rerank_score": score})
    return result
