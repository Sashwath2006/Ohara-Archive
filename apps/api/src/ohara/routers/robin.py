"""Router: Robin Mode autonomous research endpoints.

Routes on /api/islands:
  POST   /{id}/robin        → trigger research (202)
  GET    /{id}/robin        → status + events + sources_added
"""

from __future__ import annotations

import uuid

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ohara.db.models import Island, RobinResearch
from ohara.db.session import get_session

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/islands", tags=["robin"])


# ── Pydantic schemas ──────────────────────────────────────────────────────────

class RobinTriggerIn(BaseModel):
    topic: str


class RobinTriggerOut(BaseModel):
    task_id: str
    robin_id: str
    status: str


class RobinOut(BaseModel):
    id: str
    island_id: str
    topic: str
    status: str
    events: list[dict]
    sources_added: int
    error_message: str | None = None
    created_at: str
    updated_at: str


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post(
    "/{island_id}/robin",
    response_model=RobinTriggerOut,
    status_code=status.HTTP_202_ACCEPTED,
)
async def trigger_robin(
    island_id: uuid.UUID,
    body: RobinTriggerIn,
    session: AsyncSession = Depends(get_session),
) -> RobinTriggerOut:
    """Launch Robin Mode autonomous research on a topic."""
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")

    if not body.topic or not body.topic.strip():
        raise HTTPException(status_code=422, detail="topic must not be empty")

    # Create RobinResearch row
    robin = RobinResearch(
        island_id=island_id,
        topic=body.topic.strip()[:500],
    )
    session.add(robin)
    await session.flush()
    await session.refresh(robin)
    robin_id = str(robin.id)
    await session.commit()

    from ohara.tasks.research import run_robin_research

    task = run_robin_research.delay(robin_id, str(island_id), body.topic.strip())
    log.info("robin.trigger", island_id=str(island_id), robin_id=robin_id, task_id=task.id)
    return RobinTriggerOut(task_id=task.id, robin_id=robin_id, status="processing")


@router.get("/{island_id}/robin", response_model=list[RobinOut])
async def get_robin_list(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> list[RobinOut]:
    """List all Robin Mode research runs for an island (newest first)."""
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")

    result = await session.execute(
        select(RobinResearch)
        .where(RobinResearch.island_id == island_id)
        .order_by(RobinResearch.created_at.desc())
        .limit(20)
    )
    rows = result.scalars().all()

    return [
        RobinOut(
            id=str(r.id),
            island_id=str(r.island_id),
            topic=r.topic,
            status=r.status,
            events=r.events or [],
            sources_added=r.sources_added or 0,
            error_message=r.error_message or None,
            created_at=r.created_at.isoformat(),
            updated_at=r.updated_at.isoformat(),
        )
        for r in rows
    ]


@router.get("/{island_id}/robin/{robin_id}", response_model=RobinOut)
async def get_robin_run(
    island_id: uuid.UUID,
    robin_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> RobinOut:
    """Get a specific Robin Mode research run."""
    result = await session.execute(
        select(RobinResearch).where(
            RobinResearch.id == robin_id,
            RobinResearch.island_id == island_id,
        )
    )
    r = result.scalar_one_or_none()
    if not r:
        raise HTTPException(status_code=404, detail="Research run not found")

    return RobinOut(
        id=str(r.id),
        island_id=str(r.island_id),
        topic=r.topic,
        status=r.status,
        events=r.events or [],
        sources_added=r.sources_added or 0,
        error_message=r.error_message or None,
        created_at=r.created_at.isoformat(),
        updated_at=r.updated_at.isoformat(),
    )
