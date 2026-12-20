"""Router: /api/islands/{island_id}/sources — ingest management."""

from __future__ import annotations

import asyncio
import json
import os
import uuid
from collections.abc import AsyncGenerator
from pathlib import Path

import aiofiles
import structlog
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from ohara.core.limiter import limiter
from ohara.db.models import Source, SourceStatus, SourceType
from ohara.db.session import get_session, get_session_factory
from ohara.schemas.source import SourceCreate, SourceOut, SourceStatusOut
from ohara.tasks.ingest import ingest_source

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/islands/{island_id}/sources", tags=["sources"])

UPLOAD_DIR = Path(os.getenv("OHARA_UPLOAD_DIR", "/tmp/ohara_uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


# ── PDF upload ────────────────────────────────────────────────────────────────

@router.post(
    "/upload",
    response_model=SourceOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a PDF file for ingest",
)
@limiter.limit("10/minute")
async def upload_pdf(
    request: Request,
    island_id: uuid.UUID,
    file: UploadFile = File(...),
    title: str = Form(default=""),
    session: AsyncSession = Depends(get_session),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported on this endpoint")

    # Save to disk
    dest = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
    async with aiofiles.open(dest, "wb") as fh:
        while chunk := await file.read(1024 * 1024):  # 1 MB chunks
            await fh.write(chunk)

    source = Source(
        island_id=island_id,
        source_type=SourceType.pdf,
        title=title or file.filename,
        location=str(dest),
        status=SourceStatus.pending,
    )
    session.add(source)
    await session.commit()
    await session.refresh(source)

    # Enqueue Celery task
    task = ingest_source.delay(str(source.id))
    source.task_id = task.id
    await session.commit()
    await session.refresh(source)

    log.info("source.enqueued", source_id=str(source.id), source_type="pdf", task_id=task.id)
    return source


# ── URL / YouTube / Paste ingest ──────────────────────────────────────────────

@router.post(
    "",
    response_model=SourceOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Add a URL, YouTube video, or paste for ingest",
)
@limiter.limit("10/minute")
async def create_source(
    request: Request,
    island_id: uuid.UUID,
    body: SourceCreate,
    session: AsyncSession = Depends(get_session),
):
    if body.source_type in {SourceType.url, SourceType.youtube}:
        if not body.url:
            raise HTTPException(status_code=400, detail="url is required for url/youtube sources")
        location = body.url
    elif body.source_type == SourceType.paste:
        if not body.content:
            raise HTTPException(status_code=400, detail="content is required for paste sources")
        location = body.content  # stored inline; fine for paste MVP
    else:
        raise HTTPException(status_code=400, detail="Unsupported source_type")

    source = Source(
        island_id=island_id,
        source_type=body.source_type,
        title=body.title or (body.url or "Paste"),
        location=location,
        status=SourceStatus.pending,
    )
    session.add(source)
    await session.commit()
    await session.refresh(source)

    task = ingest_source.delay(str(source.id))
    source.task_id = task.id
    await session.commit()
    await session.refresh(source)

    log.info(
        "source.enqueued",
        source_id=str(source.id),
        source_type=body.source_type,
        task_id=task.id,
    )
    return source


# ── List / Status / Delete ────────────────────────────────────────────────────

@router.get("", response_model=list[SourceOut])
async def list_sources(
    island_id: uuid.UUID,
    q: str | None = None,
    status: SourceStatus | None = None,
    source_type: SourceType | None = None,
    session: AsyncSession = Depends(get_session),
):
    """List sources for an island with optional search + filter.

    Query params:
    - ``q``: case-insensitive substring match on ``title``
    - ``status``: filter by exact ``SourceStatus`` value
    - ``source_type``: filter by exact ``SourceType`` value
    """
    stmt = (
        select(Source)
        .where(Source.island_id == island_id)
    )
    if q:
        stmt = stmt.where(func.lower(Source.title).contains(func.lower(q)))
    if status is not None:
        stmt = stmt.where(Source.status == status)
    if source_type is not None:
        stmt = stmt.where(Source.source_type == source_type)
    stmt = stmt.order_by(Source.created_at.desc())
    result = await session.execute(stmt)
    return result.scalars().all()


@router.get("/{source_id}/status", response_model=SourceStatusOut)
async def get_source_status(
    island_id: uuid.UUID,
    source_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    source = await session.get(Source, source_id)
    if not source or source.island_id != island_id:
        raise HTTPException(status_code=404, detail="Source not found")
    return source


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_source(
    island_id: uuid.UUID,
    source_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    source = await session.get(Source, source_id)
    if not source or source.island_id != island_id:
        raise HTTPException(status_code=404, detail="Source not found")
    # Remove from ChromaDB
    try:
        from ohara.core import vectorstore as vs
        vs.delete_source(str(island_id), str(source_id))
    except Exception as exc:
        log.warning("source.chroma_delete_failed", error=str(exc))
    await session.delete(source)
    await session.commit()


# ── SSE status stream ──────────────────────────────────────────────────────────

@router.get("/{source_id}/status/stream")
async def stream_source_status(
    island_id: uuid.UUID,
    source_id: uuid.UUID,
    request: Request,
) -> EventSourceResponse:
    """SSE: stream status ticks until the source reaches a terminal state.

    Yields JSON events: ``{"status": "...", "error_message": null | "..."}``
    Closes automatically on ``complete`` or ``error``.
    """

    async def event_gen() -> AsyncGenerator:
        factory = get_session_factory()
        while True:
            if await request.is_disconnected():
                log.debug("source.status_stream.disconnected", source_id=str(source_id))
                break

            async with factory() as sess:
                source = await sess.get(Source, source_id)

            if not source or source.island_id != island_id:
                yield {"data": json.dumps({"error": "not_found"})}
                break

            payload = {
                "source_id": str(source.id),
                "status": source.status.value,
                "error_message": source.error_message,
            }
            yield {"data": json.dumps(payload)}

            if source.status in {SourceStatus.complete, SourceStatus.error}:
                log.debug(
                    "source.status_stream.terminal",
                    source_id=str(source_id),
                    status=source.status.value,
                )
                break

            await asyncio.sleep(1)

    return EventSourceResponse(event_gen())


# ── Gate 9: Document upload (docx / pptx) ─────────────────────────────────────

_DOCUMENT_EXTS: dict[str, str] = {".docx": "docx", ".pptx": "pptx"}

@router.post(
    "/upload/document",
    response_model=SourceOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload a .docx or .pptx file for ingest",
)
async def upload_document(
    island_id: uuid.UUID,
    file: UploadFile = File(...),
    title: str = Form(default=""),
    session: AsyncSession = Depends(get_session),
):
    fname = (file.filename or "").lower()
    ext = next((e for e in _DOCUMENT_EXTS if fname.endswith(e)), None)
    if ext is None:
        raise HTTPException(
            status_code=400,
            detail="Only .docx and .pptx files are supported on this endpoint",
        )
    source_type_str = _DOCUMENT_EXTS[ext]

    dest = UPLOAD_DIR / f"{uuid.uuid4()}_{file.filename}"
    async with aiofiles.open(dest, "wb") as fh:
        while chunk := await file.read(1024 * 1024):
            await fh.write(chunk)

    source = Source(
        island_id=island_id,
        source_type=SourceType(source_type_str),
        title=title or file.filename,
        location=str(dest),
        status=SourceStatus.pending,
    )
    session.add(source)
    await session.commit()
    await session.refresh(source)

    task = ingest_source.delay(str(source.id))
    source.task_id = task.id
    await session.commit()
    await session.refresh(source)

    log.info(
        "source.enqueued",
        source_id=str(source.id),
        source_type=source_type_str,
        task_id=task.id,
    )
    return source


# ── Gate 9: Retry failed source ────────────────────────────────────────────────

@router.post(
    "/{source_id}/retry",
    response_model=SourceOut,
    status_code=status.HTTP_200_OK,
    summary="Re-queue a failed source for ingest",
)
async def retry_source(
    island_id: uuid.UUID,
    source_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Reset an error-state source to pending and re-enqueue its ingest task.

    Returns 409 if the source is not in ``error`` state (nothing to retry).
    """
    source = await session.get(Source, source_id)
    if not source or source.island_id != island_id:
        raise HTTPException(status_code=404, detail="Source not found")
    if source.status != SourceStatus.error:
        raise HTTPException(
            status_code=409,
            detail=f"Source is in '{source.status}' state; only 'error' sources can be retried",
        )

    source.status = SourceStatus.pending
    source.error_message = ""
    source.task_id = ""
    session.add(source)
    await session.commit()
    await session.refresh(source)

    task = ingest_source.delay(str(source.id))
    source.task_id = task.id
    await session.commit()
    await session.refresh(source)

    log.info("source.retry_enqueued", source_id=str(source.id), task_id=task.id)
    return source
