"""Embedding wrapper — routes to OpenAI or Ollama based on OHARA_MODE."""

from __future__ import annotations

import httpx

from ohara.core.config import settings

_BATCH_SIZE = 100  # OpenAI max is 2048 inputs; keep 100 for safety


def _openai_embed(texts: list[str]) -> list[list[float]]:
    """Synchronous OpenAI embedding (used inside Celery workers)."""
    import openai  # noqa: PLC0415 — intentional lazy import
    client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
    response = client.embeddings.create(
        input=texts,
        model=settings.OPENAI_EMBED_MODEL,
    )
    # Order is guaranteed by the API
    return [item.embedding for item in sorted(response.data, key=lambda x: x.index)]


def _ollama_embed(texts: list[str]) -> list[list[float]]:
    """
    Synchronous Ollama embedding.
    POST /api/embed  (Ollama >= 0.3; older uses /api/embeddings with single input)
    """
    embeddings: list[list[float]] = []
    with httpx.Client(timeout=120) as client:
        for text in texts:
            resp = client.post(
                f"{settings.OLLAMA_BASE_URL}/api/embeddings",
                json={"model": settings.OLLAMA_EMBED_MODEL, "prompt": text},
            )
            resp.raise_for_status()
            embeddings.append(resp.json()["embedding"])
    return embeddings


def embed(texts: list[str]) -> list[list[float]]:
    """
    Embed a list of texts in batches.

    Mode is driven by settings.OHARA_MODE:
      - "cloud"  → OpenAI text-embedding-3-small
      - "local"  → Ollama mxbai-embed-large
    """
    if not texts:
        return []

    all_embeddings: list[list[float]] = []
    for i in range(0, len(texts), _BATCH_SIZE):
        batch = texts[i : i + _BATCH_SIZE]
        if settings.OHARA_MODE == "cloud":
            all_embeddings.extend(_openai_embed(batch))
        else:
            all_embeddings.extend(_ollama_embed(batch))

    return all_embeddings


async def embed_async(texts: list[str]) -> list[list[float]]:
    """
    Async embedding for use in FastAPI request handlers.
    Thin wrapper — heavy I/O happens in the OpenAI client.
    """
    if not texts:
        return []

    all_embeddings: list[list[float]] = []
    if settings.OHARA_MODE == "cloud":
        import openai  # noqa: PLC0415 — intentional lazy import
        async_client = openai.AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        for i in range(0, len(texts), _BATCH_SIZE):
            batch = texts[i : i + _BATCH_SIZE]
            response = await async_client.embeddings.create(
                input=batch,
                model=settings.OPENAI_EMBED_MODEL,
            )
            all_embeddings.extend(
                item.embedding
                for item in sorted(response.data, key=lambda x: x.index)
            )
    else:
        # Ollama has no native async client — offload to thread
        import asyncio

        loop = asyncio.get_event_loop()
        all_embeddings = await loop.run_in_executor(None, embed, texts)

    return all_embeddings
