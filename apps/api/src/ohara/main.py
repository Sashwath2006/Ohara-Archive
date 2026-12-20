"""FastAPI application factory."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from ohara.core.config import settings
from ohara.core.limiter import limiter
from ohara.core.logging import configure_logging, get_logger
from ohara.middleware.request_id import RequestIDMiddleware
from ohara.middleware.security import SecurityHeadersMiddleware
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
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        lifespan=lifespan,
    )

    # ── Rate limiter state ─────────────────────────────────────────────────
    app.state.limiter = limiter

    # ── Middleware (applied bottom-up — last added = outermost) ────────────
    # 1. CORS (innermost)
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

    # 2. SlowAPI rate limiting
    app.add_middleware(SlowAPIMiddleware)

    # 3. Request ID injection + structlog binding
    app.add_middleware(RequestIDMiddleware)

    # 4. Security headers (outermost)
    app.add_middleware(SecurityHeadersMiddleware)

    # ── Exception handlers ─────────────────────────────────────────────────
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = request.headers.get("X-Request-ID", "")
        logger.warning(
            "validation_error",
            path=str(request.url),
            errors=exc.errors(),
            request_id=request_id,
        )
        return JSONResponse(
            status_code=422,
            content={
                "error": "validation_error",
                "detail": exc.errors(),
                "request_id": request_id,
            },
        )

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = request.headers.get("X-Request-ID", str(uuid.uuid4()))
        logger.error(
            "unhandled_exception",
            path=str(request.url),
            error=str(exc),
            request_id=request_id,
            exc_info=True,
        )
        return JSONResponse(
            status_code=500,
            content={
                "error": "internal_server_error",
                "detail": str(exc) if settings.DEBUG else "An unexpected error occurred.",
                "request_id": request_id,
            },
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
