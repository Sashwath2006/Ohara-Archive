"""Celery task: generate the island-wide Scroll (FAQ/glossary/timeline/key facts).

Triggered manually via POST /api/islands/{id}/scroll.
Reads all source chunks from ChromaDB, calls the LLM, writes to `scrolls` table.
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


def _update_scroll(session: Session, scroll_id: str, **fields) -> None:
    set_clauses = ", ".join(f"{k} = :{k}" for k in fields)
    session.execute(
        text(f"UPDATE scrolls SET {set_clauses}, updated_at = now() WHERE id = :id"),
        {**fields, "id": scroll_id},
    )
    session.commit()


def _create_scroll_row(session: Session, island_id: str) -> str:
    result = session.execute(
        text(
            "INSERT INTO scrolls (island_id, status) "
            "VALUES (:island_id, 'pending') "
            "RETURNING id"
        ),
        {"island_id": island_id},
    )
    session.commit()
    return str(result.scalar_one())


def _get_island_chunks(island_id: str, limit: int = 60) -> list[str]:
    """Fetch up to `limit` text chunks from all sources in the island."""
    from ohara.core.vectorstore import get_client

    client = get_client()
    collection_name = f"island_{island_id.replace('-', '_')}"
    try:
        col = client.get_collection(collection_name)
    except Exception:
        return []

    results = col.get(include=["documents"], limit=limit)
    return results.get("documents") or []


@celery_app.task(
    name="ohara.tasks.scroll.generate_scroll",
    bind=True,
    max_retries=2,
    default_retry_delay=20,
    acks_late=True,
    queue="briefing",
    soft_time_limit=180,   # 3 min
    time_limit=240,        # 4 min hard
)
def generate_scroll(self: Task, scroll_id: str, island_id: str) -> dict:
    """Generate and persist the island Scroll."""
    log_ctx = log.bind(scroll_id=scroll_id, island_id=island_id, task_id=self.request.id)
    log_ctx.info("scroll.started")

    try:
        with _get_session() as session:
            _update_scroll(session, scroll_id, status="processing")

        chunks = _get_island_chunks(island_id)
        if not chunks:
            with _get_session() as session:
                _update_scroll(
                    session, scroll_id, status="error", error_message="No chunks in island"
                )
            return {"warning": "no chunks"}

        from ohara.core.briefer import generate_scroll as _llm_scroll

        result = _llm_scroll(chunks=chunks)

        import json

        with _get_session() as session:
            _update_scroll(
                session,
                scroll_id,
                status="complete",
                faqs=json.dumps(result["faqs"]),
                glossary=json.dumps(result["glossary"]),
                timeline=json.dumps(result["timeline"]),
                key_facts=json.dumps(result["key_facts"]),
            )

        log_ctx.info("scroll.complete", scroll_id=scroll_id)
        return {"scroll_id": scroll_id}

    except Exception as exc:
        log_ctx.exception("scroll.failed", error=str(exc))
        try:
            with _get_session() as session:
                _update_scroll(session, scroll_id, status="error", error_message=str(exc)[:1000])
        except Exception:
            pass
        raise self.retry(exc=exc)
