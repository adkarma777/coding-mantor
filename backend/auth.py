"""Clerk JWT verification.

Security model:
- If CLERK_SECRET_KEY is set, every protected request MUST carry a valid,
  unexpired RS256 token signed by a Clerk JWKS key. There is no fallback.
- The shared "dev_guest_user" is only used when DEBUG=true AND Clerk is not
  configured (local development without an auth provider).
- If neither is true, protected routes fail closed with 503.
"""
import asyncio
import logging
import time
from typing import Optional

import httpx
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

from config import settings

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)

CLERK_JWKS_URL = "https://api.clerk.com/v1/jwks"
DEV_GUEST_USER = "dev_guest_user"

JWKS_TTL_SECONDS = 3600          # refresh signing keys hourly
JWKS_MIN_REFRESH_INTERVAL = 60   # throttle forced refreshes on unknown `kid`
CLOCK_SKEW_LEEWAY = 5            # seconds

_jwks_cache: dict | None = None
_jwks_fetched_at: float = 0.0
_jwks_lock = asyncio.Lock()

_UNAUTHORIZED = {"WWW-Authenticate": "Bearer"}


def _authorized_parties() -> set[str]:
    return {p.strip().rstrip("/") for p in settings.clerk_authorized_parties.split(",") if p.strip()}


async def _fetch_jwks() -> dict:
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(
            CLERK_JWKS_URL,
            headers={"Authorization": f"Bearer {settings.clerk_secret_key}"},
        )
        resp.raise_for_status()
        return resp.json()


async def get_jwks(force_refresh: bool = False) -> dict:
    """Return cached JWKS; refetch when stale, or when forced (key rotation)."""
    global _jwks_cache, _jwks_fetched_at
    now = time.monotonic()
    stale = _jwks_cache is None or now - _jwks_fetched_at > JWKS_TTL_SECONDS
    can_force = now - _jwks_fetched_at > JWKS_MIN_REFRESH_INTERVAL
    if not stale and not (force_refresh and can_force):
        return _jwks_cache

    async with _jwks_lock:
        # Another coroutine may have refreshed while we waited.
        if _jwks_cache is not None and time.monotonic() - _jwks_fetched_at <= JWKS_MIN_REFRESH_INTERVAL:
            return _jwks_cache
        try:
            _jwks_cache = await _fetch_jwks()
            _jwks_fetched_at = time.monotonic()
        except httpx.HTTPError as e:
            logger.error("Failed to fetch Clerk JWKS: %s", e)
            if _jwks_cache is None:
                raise HTTPException(503, "Authentication service unavailable")
            # Keep serving the last known keys rather than locking everyone out.
    return _jwks_cache


def _find_key(jwks: dict, kid: str | None) -> dict | None:
    return next((k for k in jwks.get("keys", []) if k.get("kid") == kid), None)


async def verify_clerk_token(token: str) -> dict:
    """Verify a Clerk session JWT and return its claims. Raises 401 on any failure."""
    try:
        header = jwt.get_unverified_header(token)
    except JWTError:
        raise HTTPException(401, "Invalid token", headers=_UNAUTHORIZED)

    if header.get("alg") != "RS256":
        raise HTTPException(401, "Invalid token", headers=_UNAUTHORIZED)

    kid = header.get("kid")
    key = _find_key(await get_jwks(), kid)
    if key is None:
        # Possibly a freshly rotated key — refresh once and retry.
        key = _find_key(await get_jwks(force_refresh=True), kid)
    if key is None:
        raise HTTPException(401, "Invalid token", headers=_UNAUTHORIZED)

    try:
        payload = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            options={
                "verify_signature": True,
                "verify_exp": True,
                "verify_nbf": True,
                "verify_iat": True,
                "verify_aud": False,  # Clerk session tokens carry no `aud`
                "require_exp": True,
                "require_sub": True,
                "leeway": CLOCK_SKEW_LEEWAY,
            },
        )
    except JWTError as e:
        logger.info("JWT verification failed: %s", e)
        raise HTTPException(401, "Invalid or expired token", headers=_UNAUTHORIZED)

    allowed = _authorized_parties()
    if allowed:
        azp = (payload.get("azp") or "").rstrip("/")
        if azp not in allowed:
            logger.warning("Rejected token with unauthorized azp=%r", azp)
            raise HTTPException(401, "Invalid token", headers=_UNAUTHORIZED)

    return payload


async def get_current_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> str:
    """FastAPI dependency: verified Clerk user id (`sub`)."""
    if settings.dev_auth_bypass:
        return DEV_GUEST_USER

    if not settings.clerk_secret_key:
        logger.error("CLERK_SECRET_KEY is not set and DEBUG is false — refusing request")
        raise HTTPException(503, "Authentication is not configured")

    if not credentials or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, "Missing authentication token", headers=_UNAUTHORIZED)

    payload = await verify_clerk_token(credentials.credentials)
    sub = payload.get("sub")
    if not sub:
        raise HTTPException(401, "Invalid token", headers=_UNAUTHORIZED)
    return sub


async def get_optional_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
) -> Optional[str]:
    """User id if a valid token is present, else None. Never raises 401."""
    if settings.dev_auth_bypass:
        return DEV_GUEST_USER
    if not credentials or not settings.clerk_secret_key:
        return None
    try:
        payload = await verify_clerk_token(credentials.credentials)
        return payload.get("sub")
    except HTTPException:
        return None
