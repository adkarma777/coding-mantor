import json
from database import get_redis
from typing import Optional
import logging

logger = logging.getLogger(__name__)

CONTEST_CACHE_TTL = 86400  # 24 hours
_memory_cache: dict[str, str] = {}


async def get_cached_contest(platform: str, contest_id: int) -> Optional[dict]:
    """Get cached contest data."""
    key = f"contest:{platform}:{contest_id}"
    try:
        client = await get_redis()
        if client:
            data = await client.get(key)
            if data:
                return json.loads(data)
    except Exception as e:
        logger.debug(f"Redis get_cached_contest error: {e}")

    if key in _memory_cache:
        return json.loads(_memory_cache[key])
    return None


async def set_cached_contest(platform: str, contest_id: int, data: dict) -> None:
    """Cache contest data with TTL."""
    key = f"contest:{platform}:{contest_id}"
    serialized = json.dumps(data)
    try:
        client = await get_redis()
        if client:
            await client.setex(key, CONTEST_CACHE_TTL, serialized)
    except Exception as e:
        logger.debug(f"Redis set_cached_contest error: {e}")

    _memory_cache[key] = serialized


async def invalidate_contest_cache(platform: str, contest_id: int) -> None:
    """Invalidate cached contest data."""
    key = f"contest:{platform}:{contest_id}"
    try:
        client = await get_redis()
        if client:
            await client.delete(key)
    except Exception as e:
        logger.debug(f"Redis invalidate_contest_cache error: {e}")

    _memory_cache.pop(key, None)


async def get_resources_cache(platform: str, contest_id: str, problem_number: str):
    key = f"resources:{platform}:{contest_id}:{problem_number}"
    try:
        redis = await get_redis()
        if redis:
            val = await redis.get(key)
            if val:
                return json.loads(val)
    except Exception as e:
        logger.debug(f"Redis get_resources_cache error: {e}")

    if key in _memory_cache:
        return json.loads(_memory_cache[key])
    return None


async def set_resources_cache(
    platform: str,
    contest_id: str,
    problem_number: str,
    data: dict,
    ttl: int = 86400,
):
    key = f"resources:{platform}:{contest_id}:{problem_number}"
    serialized = json.dumps(data)
    try:
        redis = await get_redis()
        if redis:
            await redis.setex(key, ttl, serialized)
    except Exception as e:
        logger.debug(f"Redis set_resources_cache error: {e}")

    _memory_cache[key] = serialized


async def get_daily_cache() -> dict | None:
    key = "daily:question"
    try:
        redis = await get_redis()
        if redis:
            val = await redis.get(key)
            if val:
                return json.loads(val)
    except Exception as e:
        logger.debug(f"Redis get_daily_cache error: {e}")

    if key in _memory_cache:
        return json.loads(_memory_cache[key])
    return None


async def set_daily_cache(data: dict, ttl: int):
    key = "daily:question"
    serialized = json.dumps(data)
    try:
        redis = await get_redis()
        if redis:
            await redis.setex(key, ttl, serialized)
    except Exception as e:
        logger.debug(f"Redis set_daily_cache error: {e}")

    _memory_cache[key] = serialized