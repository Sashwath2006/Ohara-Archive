"""Shared SlowAPI rate limiter instance.

Import `limiter` and apply `@limiter.limit(...)` to route functions.
The FastAPI app must add SlowAPIMiddleware and register the
_rate_limit_exceeded_handler on RateLimitExceeded.

Limits are intentionally generous for a personal/small-team app:
  - default: 60/minute per IP (most routes)
  - heavy:   10/minute per IP (ingest, query, debate, robin)
  - strict:  5/minute  per IP (share token creation)
"""

from __future__ import annotations

from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(
    key_func=get_remote_address,
    default_limits=["60/minute"],
)
