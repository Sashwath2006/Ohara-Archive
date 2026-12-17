"""Router: /api/islands — CRUD for Island workspaces."""

from __future__ import annotations

import uuid

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ohara.db.models import Island, Source
from ohara.db.session import get_session
from ohara.schemas.island import IslandCreate, IslandOut, IslandUpdate

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/islands", tags=["islands"])


@router.post("", response_model=IslandOut, status_code=status.HTTP_201_CREATED)
async def create_island(
    body: IslandCreate,
    session: AsyncSession = Depends(get_session),
) -> Island:
    island = Island(name=body.name, description=body.description)
    session.add(island)
    await session.commit()
    await session.refresh(island)
    log.info("island.created", island_id=str(island.id), name=island.name)
    return island


@router.get("", response_model=list[IslandOut])
async def list_islands(session: AsyncSession = Depends(get_session)):
    result = await session.execute(select(Island).order_by(Island.created_at.desc()))
    return result.scalars().all()


@router.get("/{island_id}", response_model=IslandOut)
async def get_island(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")
    # Attach source count
    count_q = await session.execute(
        select(func.count()).where(Source.island_id == island_id)
    )
    island.source_count = count_q.scalar_one()
    return island


@router.patch("/{island_id}", response_model=IslandOut)
async def update_island(
    island_id: uuid.UUID,
    body: IslandUpdate,
    session: AsyncSession = Depends(get_session),
):
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")
    if body.name is not None:
        island.name = body.name
    if body.description is not None:
        island.description = body.description
    await session.commit()
    await session.refresh(island)
    return island


@router.delete("/{island_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_island(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")
    await session.delete(island)
    await session.commit()
    log.info("island.deleted", island_id=str(island_id))
