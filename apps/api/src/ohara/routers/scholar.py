"""Router: Scholar's Toolkit — briefings, scroll, and expedition report export.

Routes:
  POST /api/islands/{id}/briefings/{source_id}  → trigger briefing generation
  GET  /api/islands/{id}/briefings/{source_id}  → fetch latest briefing for a source
  GET  /api/islands/{id}/briefings              → list all briefings for island
  POST /api/islands/{id}/scroll                 → trigger scroll generation
  GET  /api/islands/{id}/scroll                 → fetch latest scroll
  GET  /api/islands/{id}/export/report          → download Markdown expedition report
"""

from __future__ import annotations

import uuid

import structlog
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ohara.db.models import Briefing, Conversation, Island, Message, Scroll, Source
from ohara.db.session import get_session
from ohara.schemas.scholar import (
    BriefingOut,
    BriefingTriggerOut,
    ScrollOut,
    ScrollTriggerOut,
)

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/islands/{island_id}", tags=["scholar"])


# ── Helpers ───────────────────────────────────────────────────────────────────


async def _require_island(session: AsyncSession, island_id: uuid.UUID) -> Island:
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")
    return island


async def _require_source(
    session: AsyncSession, source_id: uuid.UUID, island_id: uuid.UUID
) -> Source:
    source = await session.get(Source, source_id)
    if not source or source.island_id != island_id:
        raise HTTPException(status_code=404, detail="Source not found in this island")
    return source


# ── Briefings ─────────────────────────────────────────────────────────────────


@router.post("/briefings/{source_id}", response_model=BriefingTriggerOut, status_code=202)
async def trigger_briefing(
    island_id: uuid.UUID,
    source_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Trigger a briefing generation task for one source."""
    await _require_island(session, island_id)
    await _require_source(session, source_id, island_id)

    # Create a pending Briefing row
    briefing = Briefing(source_id=source_id, island_id=island_id)
    session.add(briefing)
    await session.commit()
    await session.refresh(briefing)

    # Dispatch Celery task
    from ohara.tasks.briefing import generate_briefing

    task = generate_briefing.delay(str(source_id), str(island_id))
    log.info("scholar.briefing_triggered", source_id=str(source_id), task_id=task.id)

    return BriefingTriggerOut(
        briefing_id=briefing.id,
        task_id=task.id,
        status="pending",
    )


@router.get("/briefings/{source_id}", response_model=BriefingOut)
async def get_briefing(
    island_id: uuid.UUID,
    source_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Return the most recent briefing for a source (any status)."""
    await _require_island(session, island_id)
    result = await session.execute(
        select(Briefing)
        .where(Briefing.island_id == island_id, Briefing.source_id == source_id)
        .order_by(Briefing.created_at.desc())
        .limit(1)
    )
    briefing = result.scalar_one_or_none()
    if not briefing:
        raise HTTPException(status_code=404, detail="No briefing found for this source")
    return briefing


@router.get("/briefings", response_model=list[BriefingOut])
async def list_briefings(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """List all (latest) briefings for every source in an island."""
    await _require_island(session, island_id)
    result = await session.execute(
        select(Briefing)
        .where(Briefing.island_id == island_id)
        .order_by(Briefing.created_at.desc())
    )
    return result.scalars().all()


# ── Scroll ────────────────────────────────────────────────────────────────────


@router.post("/scroll", response_model=ScrollTriggerOut, status_code=202)
async def trigger_scroll(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Trigger island-wide Scroll generation (FAQ/glossary/timeline/key facts)."""
    await _require_island(session, island_id)

    scroll = Scroll(island_id=island_id)
    session.add(scroll)
    await session.commit()
    await session.refresh(scroll)

    from ohara.tasks.scroll import generate_scroll

    task = generate_scroll.delay(str(scroll.id), str(island_id))
    log.info("scholar.scroll_triggered", island_id=str(island_id), task_id=task.id)

    return ScrollTriggerOut(scroll_id=scroll.id, task_id=task.id, status="pending")


@router.get("/scroll", response_model=ScrollOut)
async def get_scroll(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Return the most recent Scroll for the island."""
    await _require_island(session, island_id)
    result = await session.execute(
        select(Scroll)
        .where(Scroll.island_id == island_id)
        .order_by(Scroll.created_at.desc())
        .limit(1)
    )
    scroll = result.scalar_one_or_none()
    if not scroll:
        raise HTTPException(status_code=404, detail="No scroll found for this island")
    return scroll


# ── Export ────────────────────────────────────────────────────────────────────


@router.get("/export/report")
async def export_report(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Generate and return a Markdown expedition report as a file download."""
    island = await _require_island(session, island_id)

    # Sources
    src_result = await session.execute(
        select(Source).where(Source.island_id == island_id).order_by(Source.created_at)
    )
    sources = src_result.scalars().all()

    # Briefings (latest per source)
    b_result = await session.execute(
        select(Briefing)
        .where(Briefing.island_id == island_id, Briefing.status == "complete")
        .order_by(Briefing.created_at.desc())
    )
    briefings = b_result.scalars().all()

    # Latest scroll
    s_result = await session.execute(
        select(Scroll)
        .where(Scroll.island_id == island_id, Scroll.status == "complete")
        .order_by(Scroll.created_at.desc())
        .limit(1)
    )
    scroll = s_result.scalar_one_or_none()

    # Conversations + messages
    c_result = await session.execute(
        select(Conversation)
        .where(Conversation.island_id == island_id)
        .order_by(Conversation.created_at)
    )
    conversations_orm = c_result.scalars().all()
    conversations: list[dict] = []
    for convo in conversations_orm:
        m_result = await session.execute(
            select(Message)
            .where(Message.conversation_id == convo.id)
            .order_by(Message.created_at)
        )
        msgs = [{"role": m.role, "content": m.content} for m in m_result.scalars().all()]
        conversations.append({"title": convo.title, "messages": msgs})

    from ohara.core.exporter import build_report

    report_md = build_report(
        island={"name": island.name, "description": island.description},
        sources=[
            {
                "id": str(s.id),
                "title": s.title,
                "source_type": s.source_type,
                "status": s.status,
                "chunk_count": s.chunk_count,
            }
            for s in sources
        ],
        briefings=[
            {
                "source_id": str(b.source_id),
                "status": b.status,
                "summary": b.summary,
                "key_topics": b.key_topics,
                "questions": b.questions,
            }
            for b in briefings
        ],
        scroll=(
            {
                "status": scroll.status,
                "faqs": scroll.faqs,
                "glossary": scroll.glossary,
                "timeline": scroll.timeline,
                "key_facts": scroll.key_facts,
            }
            if scroll
            else None
        ),
        conversations=conversations,
    )

    filename = f"ohara-report-{island.name.lower().replace(' ', '-')}.md"
    return Response(
        content=report_md.encode("utf-8"),
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
