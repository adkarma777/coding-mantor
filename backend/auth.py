from fastapi import HTTPException, Depends, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import jwt, JWTError, jwk
import httpx
from config import settings
from typing import Optional
import logging

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)

CLERK_JWKS_URL = "https://api.clerk.com/v1/jwks"
_jwks_cache: dict | None = None


async def get_jwks() -> dict:
    global _jwks_cache
    if _jwks_cache is None:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.get(
                CLERK_JWKS_URL,
                headers={"Authorization": f"Bearer {settings.clerk_secret_key}"}
            )
            resp.raise_for_status()
            _jwks_cache = resp.json()
    return _jwks_cache


async def verify_clerk_token(token: str) -> dict:
    """Verify Clerk JWT token and return payload."""

    if not settings.clerk_secret_key:
        raise HTTPException(status_code=500, detail="Clerk not configured")

    try:
        jwks = await get_jwks()

        unverified_header = jwt.get_unverified_header(token)
        print("\n=== JWT HEADER ===")
        print(unverified_header)

        unverified_claims = jwt.get_unverified_claims(token)
        print("\n=== JWT CLAIMS ===")
        print(unverified_claims)

        kid = unverified_header.get("kid")

        key = next(
            (k for k in jwks["keys"] if k["kid"] == kid),
            None
        )

        if not key:
            raise HTTPException(
                status_code=401,
                detail="Invalid token: key not found"
            )

        payload = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            options={
                "verify_signature": True,
                "verify_aud": False,
            }
        )

        print("\n=== VERIFIED PAYLOAD ===")
        print(payload)

        return payload

    except JWTError as e:
        print("\n=== JWT ERROR ===")
        print(str(e))
        logger.warning(f"JWT verification failed: {e}")
        raise HTTPException(
            status_code=401,
            detail=f"Invalid token: {str(e)}"
        )

async def get_current_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> str:
    """Extract and verify user ID from Clerk token."""
    if not credentials:
        raise HTTPException(401, "Missing authentication token")

    payload = await verify_clerk_token(credentials.credentials)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(401, "Invalid token: no subject")

    return user_id


async def get_optional_user_id(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> Optional[str]:
    """Get user ID if token is present and valid, otherwise None."""
    if not credentials:
        return None
    try:
        payload = await verify_clerk_token(credentials.credentials)
        return payload.get("sub")
    except HTTPException:
        return None