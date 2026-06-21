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