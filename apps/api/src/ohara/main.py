"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ohara.core.config import settings
from ohara.core.logging import configure_logging, get_logger
from ohara.routers.debate import router as debate_router
from ohara.routers.graph import router as graph_router
from ohara.routers.health import router as health_router
from ohara.routers.islands import router as islands_router
from ohara.routers.query import router as query_router
from ohara.routers.robin import router as robin_router
from ohara.routers.scholar import router as scholar_router
from ohara.routers.share import router as share_router
from ohara.routers.sources import router as sources_router

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    configure_logging(debug=settings.DEBUG)
    logger.info("ohara_startup", version=settings.APP_VERSION, mode=settings.OHARA_MODE)
    yield
    logger.info("ohara_shutdown")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # ── CORS ──────────────────────────────────────────────────────────────
    cors_origins = list(settings.CORS_ORIGINS)
    if settings.FRONTEND_URL and settings.FRONTEND_URL not in cors_origins:
        cors_origins.append(settings.FRONTEND_URL)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Global error handler ───────────────────────────────────────────────
    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "unhandled_exception",
            path=str(request.url),
            error=str(exc),
            exc_info=True,
        )
        return JSONResponse(
            status_code=500,
            content={"error": "internal_server_error", "detail": str(exc)},
        )

    # ── Routers ────────────────────────────────────────────────────────────
    app.include_router(health_router)
    app.include_router(islands_router)
    app.include_router(sources_router)
    app.include_router(query_router)
    app.include_router(scholar_router)
    app.include_router(debate_router)
    app.include_router(graph_router)
    app.include_router(robin_router)
    app.include_router(share_router)

    return app


app = create_app()
