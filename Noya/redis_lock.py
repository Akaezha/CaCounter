from app.cache.redis_cache import RedisCache
from app.logger import get_logger

logger = get_logger(__name__)

_LOCK_TTL_SECONDS = 30 * 60
_STATE_TTL_SECONDS = 30 * 60


class NoyaWorkflowLock:
    def __init__(self, cache: RedisCache) -> None:
        self._cache = cache

    async def acquire(self, uid: int) -> bool:
        existing = await self._cache.get(self._lock_key(uid))
        if existing is not None:
            logger.info(f"Пайплайн для uid={uid} уже выполняется, лок занят")
            return False
        await self._cache.set(self._lock_key(uid), "1", ttl_seconds=_LOCK_TTL_SECONDS)
        logger.info(f"Лок захвачен для uid={uid}")
        return True

    async def release(self, uid: int) -> None:
        await self._cache.delete(self._lock_key(uid))
        await self._cache.delete(self._state_key(uid))
        logger.info(f"Лок освобождён для uid={uid}")

    async def set_state(self, uid: int, state: str) -> None:
        await self._cache.set(self._state_key(uid), state, ttl_seconds=_STATE_TTL_SECONDS)
        logger.info(f"Состояние пайплайна uid={uid}: {state}")

    async def get_state(self, uid: int) -> str | None:
        return await self._cache.get(self._state_key(uid))

    @staticmethod
    def _lock_key(uid: int) -> str:
        return f"wf:lock:{uid}"

    @staticmethod
    def _state_key(uid: int) -> str:
        return f"wf:state:{uid}"
