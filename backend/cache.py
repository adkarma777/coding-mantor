"""JSON cache: Redis when available, bounded in-process TTL cache otherwise.

The fallback is per-process (fine for one instance / dev); with several
instances run Redis so caches are shared.
"""
import json
import logging
import time
from collections import OrderedDict
from typing import Any, Optional

from database import get_redis

logger = logging.getLogger(__name__)

CONTEST_CACHE_TTL = 86400      # 24 hours
VIDEOS_CACHE_TTL = 86400
EMPTY_RESULT_TTL = 3600        # retry sooner when a lookup found nothing (e.g. quota hiccup)


class _TTLCache:
    """Small LRU with per-entry expiry, so the fallback can't grow without bound."""

    def __init__(self, max_entries: int = 2000):
        self.max_entries = max_entries
        self._data: "OrderedDict[str, tuple[float, str]]" = OrderedDict()

    def get(self, key: str) -> Optional[str]:
        item = self._data.get(key)
        if item is None:
            return None
        expires_at, value = item
        if expires_at <= time.monotonic():
            self._data.pop(key, None)
            return None
        self._data.move_to_end(key)
        return value

    def set(self, key: str, value: str, ttl: int) -> None:
        self._data[key] = (time.monotonic() + ttl, value)
        self._data.move_to_end(key)
        while len(self._data) > self.max_entries:
            self._data.popitem(last=False)

    def delete(self, key: str) -> None:
        self._data.pop(key, None)

    def clear(self) -> None:
        self._data.clear()

    def __len__(self) -> int:
        return len(self._data)


_memory_cache = _TTLCache()


async def get_json(key: str) -> Optional[Any]:
    try:
        client = await get_redis()
        if client:
            data = await client.get(key)
            if data:
                return json.loads(data)
    except Exception as e:
        logger.debug("Redis get error for %s: %s", key, e)
    raw = _memory_cache.get(key)
    return json.loads(raw) if raw is not None else None


async def set_json(key: str, value: Any, ttl: int) -> None:
    serialized = json.dumps(value)
    try:
        client = await get_redis()
        if client:
            await client.setex(key, ttl, serialized)
    except Exception as e:
        logger.debug("Redis set error for %s: %s", key, e)
    _memory_cache.set(key, serialized, ttl)


async def delete_key(key: str) -> None:
    try:
        client = await get_redis()
        if client:
            await client.delete(key)
    except Exception as e:
        logger.debug("Redis delete error for %s: %s", key, e)
    _memory_cache.delete(key)


# ── Contest data ──────────────────────────────────────────────────────────────

async def get_cached_contest(platform: str, contest_id: int) -> Optional[dict]:
    return await get_json(f"contest:{platform}:{contest_id}")


async def set_cached_contest(platform: str, contest_id: int, data: dict) -> None:
    await set_json(f"contest:{platform}:{contest_id}", data, CONTEST_CACHE_TTL)


async def invalidate_contest_cache(platform: str, contest_id: int) -> None:
    await delete_key(f"contest:{platform}:{contest_id}")


# ── Problem resources / videos ────────────────────────────────────────────────

async def get_resources_cache(platform: str, contest_id: str, problem_number: str):
    return await get_json(f"resources:{platform}:{contest_id}:{problem_number}")


async def set_resources_cache(platform: str, contest_id: str, problem_number: str,
                              data: dict, ttl: int = 86400):
    await set_json(f"resources:{platform}:{contest_id}:{problem_number}", data, ttl)


def videos_cache_key(title: str, contest: str = "") -> str:
    norm = lambda s: " ".join(s.lower().split()).replace(" ", "_")  # noqa: E731
    return f"videos:{norm(title)}:{norm(contest)}"


async def get_cached_videos(title: str, contest: str = "") -> Optional[list]:
    return await get_json(videos_cache_key(title, contest))


async def set_cached_videos(title: str, contest: str, videos: list) -> None:
    await set_json(videos_cache_key(title, contest), videos,
                   VIDEOS_CACHE_TTL if videos else EMPTY_RESULT_TTL)


# ── Daily question ────────────────────────────────────────────────────────────

async def get_daily_cache() -> dict | None:
    return await get_json("daily:question")


async def set_daily_cache(data: dict, ttl: int):
    await set_json("daily:question", data, ttl)
