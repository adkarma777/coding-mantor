import json
from database import get_redis
from typing import Optional


CONTEST_CACHE_TTL = 86400  # 24 hours


async def get_cached_contest(platform: str, contest_id: int) -> Optional[dict]:
    """Get cached contest data."""
    client = await get_redis()
    key = f"contest:{platform}:{contest_id}"
    data = await client.get(key)
    if data:
        return json.loads(data)
    return None


async def set_cached_contest(platform: str, contest_id: int, data: dict) -> None:
    """Cache contest data with TTL."""
    client = await get_redis()
    key = f"contest:{platform}:{contest_id}"
    await client.setex(key, CONTEST_CACHE_TTL, json.dumps(data))


async def invalidate_contest_cache(platform: str, contest_id: int) -> None:
    """Invalidate cached contest data."""
    client = await get_redis()
    key = f"contest:{platform}:{contest_id}"
    await client.delete(key)


async def get_resources_cache(platform: str, contest_id: str, problem_number: str):
    redis = await get_redis()
    if not redis:
        return None
    key = f"resources:{platform}:{contest_id}:{problem_number}"
    val = await redis.get(key)
    if val:
        return json.loads(val)
    return None


async def set_resources_cache(
    platform: str,
    contest_id: str,
    problem_number: str,
    data: dict,
    ttl: int = 86400,
):
    redis = await get_redis()
    if not redis:
        return
    key = f"resources:{platform}:{contest_id}:{problem_number}"
    await redis.setex(key, ttl, json.dumps(data))


async def get_daily_cache() -> dict | None:
    redis = await get_redis()
    if not redis:
        return None
    val = await redis.get("daily:question")
    if val:
        return json.loads(val)
    return None


async def set_daily_cache(data: dict, ttl: int):
    redis = await get_redis()
    if not redis:
        return
    await redis.setex("daily:question", ttl, json.dumps(data))