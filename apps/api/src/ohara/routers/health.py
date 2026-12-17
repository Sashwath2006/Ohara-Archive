"""Health check router."""

from __future__ import annotations

from fastapi import APIRouter

from ohara.core.config import settings

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    """
    Returns 200 with version + mode.
    Gate 1 success marker — if this returns, the backend is alive.
    """
    return {
        "status": "ok",
        "version": settings.APP_VERSION,
        "mode": settings.OHARA_MODE,
    }
