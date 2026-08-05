import hashlib
from typing import Awaitable, Callable

from app.cache.redis_cache import RedisCache
from app.logger import get_logger

logger = get_logger(__name__)

WEEK_TTL_SECONDS = 7 * 24 * 3600


def make_cache_key(*parts: str) -> str:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:24]
    return f"llm:{digest}"


async def cached_llm_call(
    cache: RedisCache,
    *,
    key: str,
    ttl_seconds: int = WEEK_TTL_SECONDS,
    compute: Callable[[], Awaitable[str]],
) -> str:
    cached = await cache.get(key)
    if cached is not None:
        logger.info(f"LLM cache hit key={key}")
        return cached

    logger.info(f"LLM cache miss key={key}")
    result = await compute()
    await cache.set(key, result, ttl_seconds=ttl_seconds)
    return result
