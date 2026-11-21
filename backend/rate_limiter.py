"""Fixed-window rate limiting backed by Redis, with a per-process memory fallback.

Usage in routes (each dependency also returns the verified user id):

    user_id: str = Depends(chat_rate_limit)     # LLM chat: per-minute + per-day
    user_id: str = Depends(api_rate_limit)      # other paid APIs (YouTube)
    _: None     = Depends(public_rate_limit)    # unauthenticated, per-IP
"""
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request

from auth import get_current_user_id
from config import settings
from database import get_redis

logger = logging.getLogger(__name__)

# INCR + set TTL on first hit, atomically. Also heals keys that lost their TTL.
_LUA_HIT = """
local count = redis.call('INCR', KEYS[1])
local ttl = redis.call('TTL', KEYS[1])
if ttl < 0 then
  redis.call('EXPIRE', KEYS[1], ARGV[1])
  ttl = tonumber(ARGV[1])
end
return {count, ttl}
"""

_MEMORY_MAX_KEYS = 50_000
_memory: dict[str, tuple[int, float]] = {}   # key -> (count, reset_at monotonic)
_warned_fallback = False


@dataclass
class LimitResult:
    allowed: bool
    limit: int
    remaining: int
    retry_after: int


def _memory_hit(key: str, window: int) -> tuple[int, int]:
    now = time.monotonic()
    if len(_memory) > _MEMORY_MAX_KEYS:
        for k in [k for k, (_, reset) in _memory.items() if reset <= now]:
            _memory.pop(k, None)
        if len(_memory) > _MEMORY_MAX_KEYS:   # still full: drop everything rather than grow forever
            _memory.clear()
    count, reset_at = _memory.get(key, (0, now + window))
    if reset_at <= now:
        count, reset_at = 0, now + window
    count += 1
    _memory[key] = (count, reset_at)
    return count, max(1, int(reset_at - now))


async def hit(key: str, limit: int, window: int) -> LimitResult:
    """Count one request against `key`; window in seconds."""
    global _warned_fallback
    count = ttl = None
    try:
        redis = await get_redis()
        if redis is not None:
            count, ttl = await redis.eval(_LUA_HIT, 1, key, window)
    except Exception as e:
        logger.warning("Rate limiter Redis error, using memory fallback: %s", e)

    if count is None:
        if not _warned_fallback:
            logger.warning("Redis unavailable — rate limits are per-process only")
            _warned_fallback = True
        count, ttl = _memory_hit(key, window)

    count, ttl = int(count), max(1, int(ttl))
    return LimitResult(
        allowed=count <= limit,
        limit=limit,
        remaining=max(0, limit - count),
        retry_after=ttl,
    )


def _seconds_until_utc_midnight() -> int:
    now = datetime.now(timezone.utc)
    midnight = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return max(1, int((midnight - now).total_seconds()))


def _raise_429(result: LimitResult, message: str) -> None:
    raise HTTPException(
        status_code=429,
        detail=message,
        headers={
            "Retry-After": str(result.retry_after),
            "X-RateLimit-Limit": str(result.limit),
            "X-RateLimit-Remaining": "0",
        },
    )


def client_ip(request: Request) -> str:
    if settings.trust_proxy_headers:
        fwd = request.headers.get("x-forwarded-for")
        if fwd:
            return fwd.split(",")[0].strip()
        real = request.headers.get("x-real-ip")
        if real:
            return real.strip()
    return request.client.host if request.client else "unknown"


async def enforce(key: str, limit: int, window: int, message: str) -> LimitResult:
    result = await hit(key, limit, window)
    if not result.allowed:
        logger.info("Rate limit exceeded: %s", key)
        _raise_429(result, message)
    return result


# ── FastAPI dependencies ──────────────────────────────────────────────────────

async def chat_rate_limit(user_id: str = Depends(get_current_user_id)) -> str:
    """Per-user limits on LLM calls (the expensive path)."""
    if settings.rate_limit_enabled:
        await enforce(
            f"rl:chat:min:{user_id}",
            settings.rate_limit_chat_per_minute,
            60,
            "Too many messages — slow down and think it through for a minute.",
        )
        day = datetime.now(timezone.utc).strftime("%Y%m%d")
        await enforce(
            f"rl:chat:day:{day}:{user_id}",
            settings.rate_limit_chat_per_day,
            _seconds_until_utc_midnight(),
            "Daily message limit reached. It resets at 00:00 UTC.",
        )
    return user_id


async def api_rate_limit(user_id: str = Depends(get_current_user_id)) -> str:
    """Per-user limit for authenticated endpoints that call paid third-party APIs."""
    if settings.rate_limit_enabled:
        await enforce(
            f"rl:api:min:{user_id}",
            settings.rate_limit_api_per_minute,
            60,
            "Too many requests — please wait a moment.",
        )
    return user_id


async def public_rate_limit(request: Request) -> None:
    """Per-IP limit for unauthenticated endpoints."""
    if settings.rate_limit_enabled:
        await enforce(
            f"rl:public:min:{client_ip(request)}",
            settings.rate_limit_public_per_minute,
            60,
            "Too many requests — please wait a moment.",
        )
