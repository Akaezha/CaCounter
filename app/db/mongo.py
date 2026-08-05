from pymongo import ASCENDING, AsyncMongoClient
from pymongo.asynchronous.database import AsyncDatabase

from app.logger import get_logger

logger = get_logger(__name__)


class MongoDatabase:
    def __init__(self, uri: str, database_name: str) -> None:
        self._client: AsyncMongoClient = AsyncMongoClient(uri, tz_aware=True)
        self.db: AsyncDatabase = self._client[database_name]

    async def ping(self) -> None:
        await self.db.command("ping")
        logger.info("MongoDB connected")

    async def create_indexes(self) -> None:
        await self.db.user_profiles.create_index("telegram_user_id", unique=True)

        await self.db.food_logs.create_index(
            [("telegram_user_id", ASCENDING), ("logged_at", ASCENDING)]
        )
        logger.info("MongoDB indexes ensured")

    async def close(self) -> None:
        await self._client.close()
        logger.info("MongoDB connection closed")
