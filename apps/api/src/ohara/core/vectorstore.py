"""ChromaDB client wrapper — per-island collections."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ohara.core.chunker import Chunk
from ohara.core.config import settings

if TYPE_CHECKING:
    import chromadb

_client: "chromadb.HttpClient | None" = None


def get_client() -> "chromadb.HttpClient":
    """Return (or lazily create) the shared ChromaDB HTTP client.

    Import is deferred to first call so the ~100 MB chromadb library does not
    load at process start — avoids OOM on Railway's constrained containers.
    """
    global _client
    if _client is None:
        import chromadb  # noqa: PLC0415 — intentional lazy import
        from chromadb.config import Settings as ChromaSettings

        _client = chromadb.HttpClient(
            host=settings.CHROMA_HOST,
            port=settings.CHROMA_PORT,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
    return _client


def _collection_name(island_id: str) -> str:
    return f"island_{island_id.replace('-', '_')}"


def get_collection(island_id: str) -> chromadb.Collection:
    """Get or create the ChromaDB collection for an island."""
    client = get_client()
    return client.get_or_create_collection(
        name=_collection_name(island_id),
        metadata={"hnsw:space": "cosine"},
    )


def upsert_chunks(island_id: str, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
    """
    Upsert (chunk_text, embedding, metadata) triples into the island's collection.

    IDs are deterministic: f"{source_id}_{chunk_index}" to allow re-ingest without duplicates.
    """
    if not chunks:
        return

    collection = get_collection(island_id)

    ids = [
        f"{chunk.metadata.get('source_id', 'unknown')}_{chunk.metadata.get('chunk_index', i)}"
        for i, chunk in enumerate(chunks)
    ]
    documents = [chunk.text for chunk in chunks]
    metadatas = [
        {
            # ChromaDB metadata must be str/int/float/bool — flatten
            k: (str(v) if not isinstance(v, (str, int, float, bool)) else v)
            for k, v in chunk.metadata.items()
        }
        for chunk in chunks
    ]

    collection.upsert(
        ids=ids,
        embeddings=embeddings,
        documents=documents,
        metadatas=metadatas,
    )


def delete_source(island_id: str, source_id: str) -> None:
    """Remove all chunks belonging to a source from ChromaDB."""
    collection = get_collection(island_id)
    # ChromaDB supports where-filter deletes
    collection.delete(where={"source_id": source_id})


def get_all_chunks(island_id: str, limit: int = 100) -> list[dict[str, Any]]:
    """Retrieve up to `limit` chunks from an island collection (no embedding needed).

    Returns a list of dicts with keys: text, source_id.
    Used by the graph builder to extract concept triples.
    """
    collection = get_collection(island_id)
    count = collection.count()
    if count == 0:
        return []

    n = min(limit, count)
    results = collection.get(
        limit=n,
        include=["documents", "metadatas"],
    )
    out: list[dict[str, Any]] = []
    for i, doc in enumerate(results.get("documents") or []):
        meta = (results.get("metadatas") or [])[i] if results.get("metadatas") else {}
        out.append({"text": doc, "source_id": str(meta.get("source_id", ""))})
    return out


def query(
    island_id: str,
    query_embedding: list[float],
    top_k: int | None = None,
) -> list[dict[str, Any]]:
    """
    ANN search in the island's collection.

    Returns a list of dicts with keys: id, text, metadata, distance.
    """
    if top_k is None:
        top_k = settings.ANN_TOP_K

    collection = get_collection(island_id)
    n_results = min(top_k, collection.count())
    if n_results == 0:
        return []

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=n_results,
        include=["documents", "metadatas", "distances"],
    )

    hits: list[dict[str, Any]] = []
    for i, doc_id in enumerate(results["ids"][0]):
        hits.append(
            {
                "id": doc_id,
                "text": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "distance": results["distances"][0][i],
            }
        )
    return hits
