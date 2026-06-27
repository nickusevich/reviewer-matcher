# app/cache/redis.py
"""Redis client management (async)."""

from collections.abc import AsyncGenerator, Awaitable
from typing import cast

import redis.asyncio as redis
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from app.core.config import settings
from app.core.logging import logger


async def get_redis_client() -> AsyncGenerator[redis.Redis | None, None]:
    """Dependency that yields an async Redis client, or None if Redis is unavailable."""
    client = redis.Redis(host=settings.redis_host, port=settings.redis_port)
    try:
        # redis-py types async commands as ``Awaitable[T] | T``; narrow it for mypy.
        await cast(Awaitable[bool], client.ping())
        yield client
    except (RedisConnectionError, RedisTimeoutError):
        logger.warning("Redis is offline. Proceeding with cache-miss behavior.")
        yield None
    finally:
        await client.aclose()
        logger.debug("Redis session closed")
