"""Health check router.

GET /health        — basic liveness (always fast, used by load balancer)
GET /health/deep   — checks DB, Redis, ChromaDB connectivity; returns degraded status per service

Railway healthcheck hits /health. The /health/deep endpoint is for ops visibility.
"""

from __future__ import annotations

import time

import redis.asyncio as aioredis
from fastapi import APIRouter
from fastapi.responses import JSONResponse

from ohara.core.config import settings

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    """
    Liveness probe — returns 200 if the process is alive.
    Intentionally does NOT check dependencies (fast, used by Railway healthcheck).
    """
    return {
        "status": "ok",
        "version": settings.APP_VERSION,
        "mode": settings.OHARA_MODE,
    }


@router.get("/health/deep")
async def health_deep() -> JSONResponse:
    """
    Readiness probe — checks all external dependencies.
    Returns 200 if all healthy, 503 with per-service status if any are degraded.
    """
    checks: dict[str, dict] = {}
    overall_ok = True

    # ── Postgres ───────────────────────────────────────────────────────────
    try:
        from sqlalchemy import text

        from ohara.db.session import get_engine

        t0 = time.monotonic()
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["postgres"] = {"status": "ok", "latency_ms": round((time.monotonic() - t0) * 1000)}
    except Exception as exc:
        checks["postgres"] = {"status": "error", "error": str(exc)}
        overall_ok = False

    # ── Redis ──────────────────────────────────────────────────────────────
    try:
        t0 = time.monotonic()
        redis_url = settings.REDIS_URL
        r = aioredis.from_url(
            redis_url,
            ssl_cert_reqs=None if redis_url.startswith("rediss://") else None,
        )
        await r.ping()
        await r.aclose()
        checks["redis"] = {"status": "ok", "latency_ms": round((time.monotonic() - t0) * 1000)}
    except Exception as exc:
        checks["redis"] = {"status": "error", "error": str(exc)}
        overall_ok = False

    # ── ChromaDB ──────────────────────────────────────────────────────────
    try:
        import httpx

        t0 = time.monotonic()
        chroma_url = f"http://{settings.CHROMA_HOST}:{settings.CHROMA_PORT}/api/v1/heartbeat"
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(chroma_url)
            resp.raise_for_status()
        checks["chromadb"] = {"status": "ok", "latency_ms": round((time.monotonic() - t0) * 1000)}
    except Exception as exc:
        checks["chromadb"] = {"status": "error", "error": str(exc)}
        overall_ok = False

    status_code = 200 if overall_ok else 503
    return JSONResponse(
        status_code=status_code,
        content={
            "status": "ok" if overall_ok else "degraded",
            "version": settings.APP_VERSION,
            "mode": settings.OHARA_MODE,
            "checks": checks,
        },
    )
