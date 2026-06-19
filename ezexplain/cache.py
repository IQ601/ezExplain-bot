"""
Optional Redis cache — degrades gracefully to no-op if unavailable.
"""

from __future__ import annotations

import structlog

logger = structlog.get_logger(__name__)


class Cache:
    """Optional Redis cache. Falls back to in-memory dict if Redis is down."""

    def __init__(self) -> None:
        self._redis = None
        self._mem: dict[str, tuple[str, int]] = {}  # key -> (value, ttl_epoch)
        self._connected = False

    async def connect(self) -> None:
        from config import settings
        try:
            import redis.asyncio as aioredis
            self._redis = aioredis.from_url(settings.redis_url, decode_responses=True)
            await self._redis.ping()
            self._connected = True
            logger.info("redis_connected")
        except Exception:
            logger.info("redis_unavailable_using_memory")
            self._connected = False

    async def close(self) -> None:
        if self._redis:
            await self._redis.aclose()
            self._redis = None
        self._mem.clear()

    async def get(self, key: str) -> str | None:
        if self._redis:
            try:
                val = await self._redis.get(key)
                return val
            except Exception:
                pass
        # Fallback to in-memory
        import time
        entry = self._mem.get(key)
        if entry and (entry[1] == 0 or time.time() < entry[1]):
            return entry[0]
        self._mem.pop(key, None)
        return None

    async def set(self, key: str, value: str, ttl: int = 3600) -> None:
        import time
        self._mem[key] = (value, int(time.time()) + ttl if ttl else 0)
        if self._redis:
            try:
                await self._redis.setex(key, ttl, value)
            except Exception:
                pass

    async def delete(self, key: str) -> None:
        self._mem.pop(key, None)
        if self._redis:
            try:
                await self._redis.delete(key)
            except Exception:
                pass
