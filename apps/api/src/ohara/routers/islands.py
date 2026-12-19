"""Router: /api/islands — CRUD for Island workspaces."""

from __future__ import annotations

import uuid

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ohara.core.auth import get_optional_user_id
from ohara.db.models import Island, Source
from ohara.db.session import get_session
from ohara.schemas.island import IslandCreate, IslandOut, IslandUpdate

log = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/islands", tags=["islands"])


@router.post("", response_model=IslandOut, status_code=status.HTTP_201_CREATED)
async def create_island(
    body: IslandCreate,
    session: AsyncSession = Depends(get_session),
    user_id: str | None = Depends(get_optional_user_id),
) -> Island:
    island = Island(
        name=body.name,
        description=body.description,
        owner_id=user_id,
    )
    session.add(island)
    await session.commit()
    await session.refresh(island)
    log.info("island.created", island_id=str(island.id), name=island.name, owner=user_id)
    return island


@router.get("", response_model=list[IslandOut])
async def list_islands(
    session: AsyncSession = Depends(get_session),
    user_id: str | None = Depends(get_optional_user_id),
):
    if user_id:
        # Return islands owned by this user OR legacy un-owned islands
        result = await session.execute(
            select(Island)
            .where(or_(Island.owner_id == user_id, Island.owner_id.is_(None)))
            .order_by(Island.created_at.desc())
        )
    else:
        # Unauthenticated — return only un-owned (legacy) islands
        result = await session.execute(
            select(Island)
            .where(Island.owner_id.is_(None))
            .order_by(Island.created_at.desc())
        )
    return result.scalars().all()


@router.get("/{island_id}", response_model=IslandOut)
async def get_island(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
    user_id: str | None = Depends(get_optional_user_id),
):
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")
    _check_access(island, user_id)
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
    user_id: str | None = Depends(get_optional_user_id),
):
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")
    _check_access(island, user_id)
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
    user_id: str | None = Depends(get_optional_user_id),
):
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")
    _check_access(island, user_id)
    await session.delete(island)
    await session.commit()
    log.info("island.deleted", island_id=str(island_id))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _check_access(island: Island, user_id: str | None) -> None:
    """Raise 403 if the island is owned by someone other than the caller."""
    if island.owner_id and island.owner_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have access to this island",
        )
