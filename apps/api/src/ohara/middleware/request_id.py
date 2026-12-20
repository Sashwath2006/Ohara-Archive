"""Request ID middleware.

Generates a UUID request ID for every incoming request and:
  - Binds it to structlog context (all log lines for this request carry it)
  - Returns it in the X-Request-ID response header for client-side tracing

Respects an incoming X-Request-ID header (e.g. set by Vercel/CDN edge).
"""

from __future__ import annotations

import uuid

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

logger = structlog.get_logger(__name__)


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())

        # Bind request_id into structlog context for this request
        with structlog.contextvars.bound_contextvars(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
        ):
            response = await call_next(request)

        response.headers["X-Request-ID"] = request_id
        return response
