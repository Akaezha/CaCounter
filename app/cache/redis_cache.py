from redis.asyncio import Redis

from app.logger import get_logger

logger = get_logger(__name__)


class RedisCache:
    def __init__(self, uri: str, key_prefix: str) -> None:
        self._client = Redis.from_url(uri, decode_responses=True)
        self._key_prefix = key_prefix

    async def ping(self) -> None:
        await self._client.ping()
        logger.info("Redis connected")

    async def get(self, key: str) -> str | None:
        value = await self._client.get(self._full_key(key))
        logger.info(f"Redis get key={key} hit={value is not None}")
        return value

    async def set(
        self,
        key: str,
        value: str,
        *,
        ttl_seconds: int | None = None,
    ) -> None:
        await self._client.set(self._full_key(key), value, ex=ttl_seconds)
        logger.info(f"Redis set key={key} ttl_seconds={ttl_seconds}")

    async def delete(self, key: str) -> None:
        await self._client.delete(self._full_key(key))
        logger.info(f"Redis delete key={key}")

    async def close(self) -> None:
        await self._client.aclose()

    def _full_key(self, key: str) -> str:
        return f"{self._key_prefix}:{key}"
