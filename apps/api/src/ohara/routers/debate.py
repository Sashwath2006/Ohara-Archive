"""FastAPI router: Scholar's Debate — trigger, status, audio stream."""

from __future__ import annotations

import os

import structlog
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from ohara.core.limiter import limiter
from ohara.db.models import Island
from ohara.db.session import get_session

log = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/islands", tags=["debate"])


# ── Pydantic schemas ───────────────────────────────────────────────────────────


class DebateScriptLine(BaseModel):
    speaker: str  # "robin" | "nami"
    text: str


class DebateTriggerOut(BaseModel):
    debate_id: str
    task_id: str
    status: str


class DebateOut(BaseModel):
    id: str
    island_id: str
    status: str  # pending | processing | tts | complete | error
    script: list[DebateScriptLine]
    audio_url: str | None
    error_message: str | None
    created_at: str


# ── Helpers ────────────────────────────────────────────────────────────────────


def _audio_url(debate_id: str, request_base: str) -> str:
    return f"/api/islands/debates/{debate_id}/audio"


# ── Routes ─────────────────────────────────────────────────────────────────────


@router.post("/{island_id}/debate", status_code=202, response_model=DebateTriggerOut)
@limiter.limit("5/minute")
async def trigger_debate(
    request: Request,
    island_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Dispatch a debate generation task for the island."""
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")

    from ohara.tasks.debate import generate_debate

    task = generate_debate.delay(island_id)
    log.info("debate.dispatched", island_id=island_id, task_id=task.id)

    return DebateTriggerOut(debate_id="pending", task_id=task.id, status="pending")


@router.get("/{island_id}/debate", response_model=DebateOut)
async def get_debate(
    island_id: str,
    session: AsyncSession = Depends(get_session),
):
    """Return the latest debate for an island."""
    island = await session.get(Island, island_id)
    if not island:
        raise HTTPException(status_code=404, detail="Island not found")

    result = await session.execute(
        text(
            "SELECT id, island_id, status, script, audio_path, error_message, created_at "
            "FROM debates WHERE island_id = :island_id "
            "ORDER BY created_at DESC LIMIT 1"
        ),
        {"island_id": island_id},
    )
    row = result.fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="No debate found for this island")

    import json

    debate_id, iid, status, script_raw, audio_path, error_msg, created_at = row

    try:
        raw_lines = json.loads(script_raw) if script_raw else []
        script = [DebateScriptLine(**ln) for ln in raw_lines if isinstance(ln, dict)]
    except Exception:
        script = []

    audio_url = None
    if status == "complete" and audio_path and os.path.exists(audio_path):
        audio_url = f"/api/islands/debates/{debate_id}/audio"

    return DebateOut(
        id=str(debate_id),
        island_id=str(iid),
        status=status,
        script=script,
        audio_url=audio_url,
        error_message=error_msg or None,
        created_at=str(created_at),
    )


@router.get("/debates/{debate_id}/audio")
async def stream_debate_audio(debate_id: str):
    """Stream the stitched mp3 for a debate."""
    result_row = None
    # Minimal DB hit — just look up audio_path
    from ohara.db.session import engine as _engine

    async with _engine.connect() as conn:
        row = await conn.execute(
            text(
                "SELECT audio_path, status FROM debates WHERE id = :id"
            ),
            {"id": debate_id},
        )
        result_row = row.fetchone()

    if not result_row:
        raise HTTPException(status_code=404, detail="Debate not found")

    audio_path, status = result_row
    if status != "complete" or not audio_path:
        raise HTTPException(status_code=409, detail=f"Audio not ready (status={status})")

    if not os.path.exists(audio_path):
        raise HTTPException(status_code=404, detail="Audio file missing on disk")

    file_size = os.path.getsize(audio_path)

    def _iter():
        with open(audio_path, "rb") as f:
            while chunk := f.read(64 * 1024):
                yield chunk

    return StreamingResponse(
        _iter(),
        media_type="audio/mpeg",
        headers={
            "Content-Length": str(file_size),
            "Content-Disposition": f'inline; filename="debate-{debate_id}.mp3"',
            "Accept-Ranges": "bytes",
        },
    )
