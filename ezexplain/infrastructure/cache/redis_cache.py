"""
Redis-backed cache service with graceful in-memory fallback.

If Redis is unreachable at connect-time, the service degrades to a simple
in-memory ``dict`` (scoped to the process lifetime) and logs a warning.
This prevents the bot from crashing when Redis is temporarily down.
"""

from __future__ import annotations

import structlog

from ezexplain.domain.ports import CacheService
from config import settings

logger = structlog.get_logger()


class RedisCacheService(CacheService):
    """Cache service backed by Redis, with in-memory fallback.

    Args:
        redis_url: Redis connection URL.  Defaults to ``settings.redis_url``.
    """

    def __init__(self, redis_url: str | None = None) -> None:
        self._redis_url = redis_url or settings.redis_url
        self._redis = None
        self._fallback_store: dict[str, str] = {}
        self._connected = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def connect(self) -> None:
        """Establish the Redis connection.

        If the connection fails, falls back to an in-memory store and
        logs a warning.  The service will continue to work, but without
        persistence across restarts.
        """
        logger.info("redis_connecting", url=self._redis_url)
        try:
            import redis.asyncio as aioredis

            self._redis = aioredis.from_url(
                self._redis_url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            await self._redis.ping()
            self._connected = True
            logger.info("redis_connected")
        except ImportError:
            logger.warning(
                "redis_package_not_installed_using_fallback",
            )
            self._redis = None
            self._connected = False
        except Exception as exc:
            logger.warning(
                "redis_unavailable_using_fallback",
                error=str(exc),
            )
            self._redis = None
            self._connected = False

    async def close(self) -> None:
        """Close the Redis connection if open."""
        if self._redis is not None:
            try:
                await self._redis.aclose()
                logger.info("redis_disconnected")
            except Exception as exc:
                logger.warning("redis_close_error", error=str(exc))
        self._redis = None
        self._connected = False

    # ------------------------------------------------------------------
    # Cache operations
    # ------------------------------------------------------------------

    async def get(self, key: str) -> str | None:
        """Retrieve a value by key.

        Returns ``None`` if the key does not exist or has expired.
        """
        log = logger.bind(key=key)
        if self._connected and self._redis is not None:
            try:
                value = await self._redis.get(key)
                log.debug("cache_get", hit=value is not None)
                return value
            except Exception as exc:
                log.warning("cache_get_error_falling_back", error=str(exc))
                self._connected = False
                return self._fallback_store.get(key)
        else:
            return self._fallback_store.get(key)

    async def set(self, key: str, value: str, ttl: int = 3600) -> None:
        """Store a value with a TTL in seconds.

        Args:
            key: Cache key.
            value: Value to cache.
            ttl: Time-to-live in seconds (default 3600 = 1 hour).
        """
        log = logger.bind(key=key, ttl=ttl)
        if self._connected and self._redis is not None:
            try:
                await self._redis.setex(key, ttl, value)
                log.debug("cache_set")
            except Exception as exc:
                log.warning("cache_set_error_falling_back", error=str(exc))
                self._connected = False
                self._fallback_store[key] = value
        else:
            self._fallback_store[key] = value

    async def delete(self, key: str) -> None:
        """Remove a key from the cache."""
        log = logger.bind(key=key)
        if self._connected and self._redis is not None:
            try:
                await self._redis.delete(key)
                log.debug("cache_delete")
            except Exception as exc:
                log.warning("cache_delete_error_falling_back", error=str(exc))
                self._connected = False
                self._fallback_store.pop(key, None)
        else:
            self._fallback_store.pop(key, None)
