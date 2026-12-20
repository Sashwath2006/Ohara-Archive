"""Celery task: full ingest pipeline — parse → chunk → embed → store."""

from __future__ import annotations

import structlog
from celery import Task
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from ohara.core.celery import celery_app
from ohara.core.config import settings

log = structlog.get_logger(__name__)

# ── Synchronous DB helpers (used inside worker, no async event loop) ─────────
# Workers use a plain sync psycopg2-style connection via SQLAlchemy sync engine.
# Engine is lazy-initialised (via _get_session) so imports work in test without a live DB.

_sync_engine = None
_SyncSession = None


def _get_session() -> Session:
    """Return a new sync session, initialising the engine on first call."""
    global _sync_engine, _SyncSession  # noqa: PLW0603
    if _sync_engine is None:
        _sync_url = settings.DATABASE_URL.replace("+asyncpg", "+psycopg2")
        _sync_engine = create_engine(_sync_url, pool_pre_ping=True)
        _SyncSession = sessionmaker(bind=_sync_engine)
    return _SyncSession()


def _update_source(session: Session, source_id: str, **fields) -> None:
    """Update a Source row via raw SQL to avoid importing ORM in the worker."""
    set_clauses = ", ".join(f"{k} = :{k}" for k in fields)
    session.execute(
        text(f"UPDATE sources SET {set_clauses}, updated_at = now() WHERE id = :id"),
        {**fields, "id": source_id},
    )
    session.commit()


def _get_source(session: Session, source_id: str) -> dict | None:
    row = session.execute(
        text("SELECT id, island_id, source_type, location, title FROM sources WHERE id = :id"),
        {"id": source_id},
    ).mappings().first()
    return dict(row) if row else None


# ── Task ──────────────────────────────────────────────────────────────────────

@celery_app.task(
    name="ohara.tasks.ingest.ingest_source",
    bind=True,
    max_retries=3,
    default_retry_delay=30,
    acks_late=True,
    queue="ingest",
    soft_time_limit=300,   # 5 min — raises SoftTimeLimitExceeded for clean shutdown
    time_limit=360,        # 6 min — hard kill
)
def ingest_source(self: Task, source_id: str) -> dict:
    """
    Full ingest pipeline for a single Source row.

    Stages:
      1. Set status = "processing"
      2. Dispatch to the right adapter (pdf / url / youtube / paste)
      3. Hierarchically chunk
      4. Batch-embed
      5. Upsert into ChromaDB
      6. Set status = "complete" with chunk_count
    On any exception: set status = "error" with error_message, then re-raise.
    """
    log_ctx = log.bind(source_id=source_id, task_id=self.request.id)
    log_ctx.info("ingest.started")

    with _get_session() as session:
        source = _get_source(session, source_id)
        if not source:
            log_ctx.error("ingest.source_not_found")
            return {"error": "source not found"}

        island_id = str(source["island_id"])
        source_type = source["source_type"]
        location = source["location"]

        try:
            _update_source(session, source_id, status="processing")

            # ── 1. Parse ──────────────────────────────────────────────────
            log_ctx.info("ingest.parsing", source_type=source_type)
            raw_chunks = _dispatch_parser(source_type, location, source_id)
            log_ctx.info("ingest.parsed", raw_chunk_count=len(raw_chunks))

            if not raw_chunks:
                _update_source(
                    session,
                    source_id,
                    status="error",
                    error_message="Parser returned no content",
                )
                return {"warning": "no content extracted"}

            # ── 2. Chunk ──────────────────────────────────────────────────
            from ohara.core.chunker import chunk_many

            chunks = chunk_many(raw_chunks)
            log_ctx.info("ingest.chunked", chunk_count=len(chunks))

            # ── 3. Embed ──────────────────────────────────────────────────
            from ohara.core.embedder import embed

            texts = [c.text for c in chunks]
            log_ctx.info("ingest.embedding", batch_size=len(texts), mode=settings.OHARA_MODE)
            embeddings = embed(texts)
            log_ctx.info("ingest.embedded", vector_count=len(embeddings))

            # ── 4. Store ──────────────────────────────────────────────────
            from ohara.core.vectorstore import upsert_chunks

            upsert_chunks(island_id, chunks, embeddings)
            log_ctx.info("ingest.stored", island_id=island_id)

            # ── 5. Update DB ──────────────────────────────────────────────
            _update_source(session, source_id, status="complete", chunk_count=len(chunks))
            log_ctx.info("ingest.complete", chunk_count=len(chunks))

            # ── 6. Auto-trigger briefing ──────────────────────────────────
            try:
                from ohara.tasks.briefing import generate_briefing

                generate_briefing.delay(source_id, island_id)
                log_ctx.info("ingest.briefing_queued", source_id=source_id)
            except Exception as brief_exc:
                log_ctx.warning("ingest.briefing_queue_failed", error=str(brief_exc))

            return {"chunk_count": len(chunks)}

        except Exception as exc:
            log_ctx.exception("ingest.failed", error=str(exc))
            try:
                _update_source(session, source_id, status="error", error_message=str(exc)[:1000])
            except Exception:
                pass
            raise self.retry(exc=exc)


def _dispatch_parser(source_type: str, location: str, source_id: str):
    """Route to the correct ingest adapter."""
    if source_type == "pdf":
        from ohara.ingest.pdf import parse_pdf
        return parse_pdf(location, source_id)
    elif source_type == "url":
        from ohara.ingest.url import parse_url
        return parse_url(location, source_id)
    elif source_type == "youtube":
        from ohara.ingest.youtube import parse_youtube
        return parse_youtube(location, source_id)
    elif source_type == "paste":
        # location holds the text itself for paste sources
        from ohara.ingest.paste import parse_paste
        return parse_paste(location, source_id)
    elif source_type == "docx":
        from ohara.ingest.docx import parse_docx
        return parse_docx(location, source_id)
    elif source_type == "pptx":
        from ohara.ingest.pptx import parse_pptx
        return parse_pptx(location, source_id)
    else:
        raise ValueError(f"Unknown source_type: {source_type!r}")
