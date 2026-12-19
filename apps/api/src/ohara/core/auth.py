"""Clerk JWT verification + FastAPI dependency helpers."""

from __future__ import annotations

import httpx
import structlog
from fastapi import Depends, HTTPException, Request, status
from jose import JWTError, jwk, jwt

from ohara.core.config import settings

log = structlog.get_logger(__name__)

# Cache JWKS in module-level dict to avoid re-fetching on every request
_jwks_cache: dict | None = None

CLERK_JWKS_URL = "https://api.clerk.com/v1/jwks"


async def _fetch_jwks() -> dict:
    global _jwks_cache
    if _jwks_cache is not None:
        return _jwks_cache
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            CLERK_JWKS_URL,
            headers={"Authorization": f"Bearer {settings.CLERK_SECRET_KEY}"},
        )
        resp.raise_for_status()
        _jwks_cache = resp.json()
        return _jwks_cache  # type: ignore[return-value]


async def _verify_clerk_jwt(token: str) -> str:
    """Verify a Clerk session JWT and return the `sub` (user_id)."""
    try:
        # Decode header to find kid
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")

        jwks = await _fetch_jwks()
        matching = [k for k in jwks.get("keys", []) if k.get("kid") == kid]
        if not matching:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="No matching JWK found for token kid",
            )

        public_key = jwk.construct(matching[0])
        payload = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            options={"verify_aud": False},
        )
        user_id: str = payload["sub"]
        log.debug("auth.verified", user_id=user_id)
        return user_id

    except JWTError as exc:
        log.warning("auth.jwt_invalid", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
        ) from exc
    except HTTPException:
        raise
    except Exception as exc:
        log.error("auth.unexpected", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication failed",
        ) from exc


async def get_optional_user_id(request: Request) -> str | None:
    """
    FastAPI dependency — returns `user_id` if a valid Bearer JWT is present,
    None otherwise (unauthenticated requests are still allowed for now).
    """
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    if not settings.CLERK_SECRET_KEY:
        # Auth not configured — dev mode, treat as unauthenticated
        return None
    token = auth.removeprefix("Bearer ")
    try:
        return await _verify_clerk_jwt(token)
    except HTTPException:
        return None


async def require_user_id(
    user_id: str | None = Depends(get_optional_user_id),
) -> str:
    """FastAPI dependency — 401 if no valid JWT."""
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    return user_id
