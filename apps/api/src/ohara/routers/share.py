"""Router: island sharing — create share tokens + public read-only Q&A."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ohara.core.auth import get_optional_user_id
from ohara.db.models import Island, IslandShare
from ohara.db.session import get_session
from ohara.schemas.query import QueryRequest

log = structlog.get_logger(__name__)

router = APIRouter(tags=["sharing"])

# ── Schemas ───────────────────────────────────────────────────────────────────


class ShareCreate(BaseModel):
    expires_in_days: int = 30


class ShareOut(BaseModel):
    id: str
    island_id: str
    token: str
    created_by: str | None
    expires_at: datetime
    revoked: bool
    share_url: str

    model_config = {"from_attributes": True}


# ── Helpers ───────────────────────────────────────────────────────────────────


async def _get_share(token: str, session: AsyncSession) -> IslandShare:
    result = await session.execute(
        select(IslandShare).where(IslandShare.token == token)
    )
    share = result.scalar_one_or_none()
    if not share:
        raise HTTPException(status_code=404, detail="Share link not found")
    if share.revoked:
        raise HTTPException(status_code=410, detail="Share link has been revoked")
    if share.expires_at < datetime.now(tz=UTC):
        raise HTTPException(status_code=410, detail="Share link has expired")
    return share


# ── Endpoints ─────────────────────────────────────────────────────────────────


@router.post(
    "/api/islands/{island_id}/share",
    response_model=ShareOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_share(
    island_id: uuid.UUID,
    body: ShareCreate,
    session: AsyncSession = Depends(get_session),
    user_id: str | None = Depends(get_optional_user_id),
):
    """Generate a read-only share link for an island."""
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")

    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(tz=UTC) + timedelta(days=body.expires_in_days)

    share = IslandShare(
        island_id=island_id,
        token=token,
        created_by=user_id,
        expires_at=expires_at,
    )
    session.add(share)
    await session.commit()
    await session.refresh(share)

    log.info("share.created", island_id=str(island_id), share_id=str(share.id))

    return ShareOut(
        id=str(share.id),
        island_id=str(share.island_id),
        token=share.token,
        created_by=share.created_by,
        expires_at=share.expires_at,
        revoked=share.revoked,
        share_url=f"/shared/{share.token}",
    )


@router.get("/api/islands/{island_id}/share")
async def list_shares(
    island_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """List all active share tokens for an island."""
    result = await session.execute(
        select(IslandShare)
        .where(IslandShare.island_id == island_id, IslandShare.revoked.is_(False))
        .order_by(IslandShare.created_at.desc())
    )
    shares = result.scalars().all()
    return [
        ShareOut(
            id=str(s.id),
            island_id=str(s.island_id),
            token=s.token,
            created_by=s.created_by,
            expires_at=s.expires_at,
            revoked=s.revoked,
            share_url=f"/shared/{s.token}",
        )
        for s in shares
    ]


@router.delete("/api/islands/{island_id}/share/{share_id}", status_code=204)
async def revoke_share(
    island_id: uuid.UUID,
    share_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
):
    """Revoke a share link."""
    share = await session.get(IslandShare, share_id)
    if not share or share.island_id != island_id:
        raise HTTPException(status_code=404, detail="Share not found")
    share.revoked = True
    await session.commit()
    log.info("share.revoked", share_id=str(share_id))


# ── Public shared island endpoints ────────────────────────────────────────────


@router.get("/api/shared/{token}")
async def get_shared_island(
    token: str,
    session: AsyncSession = Depends(get_session),
):
    """Return island metadata for a shared link (no auth required)."""
    share = await _get_share(token, session)
    island = await session.get(Island, share.island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")
    return {
        "island_id": str(island.id),
        "name": island.name,
        "description": island.description,
        "share_token": token,
        "expires_at": share.expires_at.isoformat(),
    }


@router.post("/api/shared/{token}/query")
async def query_shared_island(
    token: str,
    body: QueryRequest,
    session: AsyncSession = Depends(get_session),
):
    """
    Public read-only Q&A on a shared island.
    Identical to the authenticated query endpoint but resolved via share token.
    """
    share = await _get_share(token, session)
    island_id = str(share.island_id)

    log.info("share.query", island_id=island_id, question_len=len(body.question))

    # Re-use the streaming logic from the query router
    from ohara.db.models import Conversation

    conversation = Conversation(island_id=share.island_id)
    session.add(conversation)
    await session.commit()
    await session.refresh(conversation)

    from ohara.routers.query import _stream_answer

    return StreamingResponse(
        _stream_answer(session, island_id, body, conversation),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/api/shared/{token}/sources")
async def list_shared_sources(
    token: str,
    session: AsyncSession = Depends(get_session),
):
    """List sources visible in a shared island."""
    from sqlalchemy import select

    from ohara.db.models import Source

    share = await _get_share(token, session)
    result = await session.execute(
        select(Source)
        .where(Source.island_id == share.island_id)
        .order_by(Source.created_at.desc())
    )
    sources = result.scalars().all()
    return [
        {
            "id": str(s.id),
            "title": s.title,
            "source_type": s.source_type,
            "status": s.status,
            "chunk_count": s.chunk_count,
        }
        for s in sources
    ]
