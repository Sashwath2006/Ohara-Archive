"""Celery task: generate a briefing for a single Source.

Auto-triggered by ingest_source once ingest is complete.
Writes results back to the `briefings` table via raw SQL (sync, same pattern as ingest).
"""

from __future__ import annotations

import structlog
from celery import Task
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from ohara.core.celery import celery_app
from ohara.core.config import settings

log = structlog.get_logger(__name__)

_sync_engine = None
_SyncSession = None


def _get_session() -> Session:
    global _sync_engine, _SyncSession  # noqa: PLW0603
    if _sync_engine is None:
        _sync_url = settings.DATABASE_URL.replace("+asyncpg", "+psycopg2")
        _sync_engine = create_engine(_sync_url, pool_pre_ping=True)
        _SyncSession = sessionmaker(bind=_sync_engine)
    return _SyncSession()


def _update_briefing(session: Session, briefing_id: str, **fields) -> None:
    set_clauses = ", ".join(f"{k} = :{k}" for k in fields)
    session.execute(
        text(f"UPDATE briefings SET {set_clauses}, updated_at = now() WHERE id = :id"),
        {**fields, "id": briefing_id},
    )
    session.commit()


def _create_briefing_row(session: Session, source_id: str, island_id: str) -> str:
    """Insert a pending Briefing row and return its id."""
    result = session.execute(
        text(
            "INSERT INTO briefings (source_id, island_id, status) "
            "VALUES (:source_id, :island_id, 'pending') "
            "RETURNING id"
        ),
        {"source_id": source_id, "island_id": island_id},
    )
    session.commit()
    return str(result.scalar_one())


def _get_source_chunks(island_id: str, source_id: str, limit: int = 20) -> tuple[str, list[str]]:
    """Fetch title and top chunk texts for a source from ChromaDB."""
    from ohara.core.vectorstore import get_client

    client = get_client()
    collection_name = f"island_{island_id.replace('-', '_')}"
    try:
        col = client.get_collection(collection_name)
    except Exception:
        return "Unknown", []

    results = col.get(
        where={"source_id": source_id},
        include=["documents", "metadatas"],
        limit=limit,
    )
    docs: list[str] = results.get("documents") or []
    metas: list[dict] = results.get("metadatas") or []
    title = metas[0].get("title", "Untitled") if metas else "Untitled"
    return title, docs


@celery_app.task(
    name="ohara.tasks.briefing.generate_briefing",
    bind=True,
    max_retries=2,
    default_retry_delay=20,
    acks_late=True,
    queue="briefing",
    soft_time_limit=180,   # 3 min
    time_limit=240,        # 4 min hard
)
def generate_briefing(self: Task, source_id: str, island_id: str) -> dict:
    """Generate and persist a briefing for one source."""
    log_ctx = log.bind(source_id=source_id, island_id=island_id, task_id=self.request.id)
    log_ctx.info("briefing.started")

    with _get_session() as session:
        briefing_id = _create_briefing_row(session, source_id, island_id)

    try:
        with _get_session() as session:
            _update_briefing(session, briefing_id, status="processing")

        title, chunks = _get_source_chunks(island_id, source_id)

        from ohara.core.briefer import generate_briefing as _llm_briefing

        result = _llm_briefing(title=title, chunks=chunks)

        import json

        with _get_session() as session:
            _update_briefing(
                session,
                briefing_id,
                status="complete",
                summary=result["summary"],
                key_topics=json.dumps(result["key_topics"]),
                questions=json.dumps(result["questions"]),
            )

        log_ctx.info("briefing.complete", briefing_id=briefing_id)
        return {"briefing_id": briefing_id}

    except Exception as exc:
        log_ctx.exception("briefing.failed", error=str(exc))
        try:
            with _get_session() as session:
                _update_briefing(
                    session, briefing_id, status="error", error_message=str(exc)[:1000]
                )
        except Exception:
            pass
        raise self.retry(exc=exc)
