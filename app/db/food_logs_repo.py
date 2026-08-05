from datetime import UTC, date, datetime, time, timedelta
from typing import Literal, Optional

from bson import ObjectId
from pymongo.asynchronous.collection import AsyncCollection

from app.logger import get_logger

logger = get_logger(__name__)

InputType = Literal["text", "photo", "voice"]


class FoodLogRepository:
    def __init__(self, collection: AsyncCollection) -> None:
        self._collection = collection

    async def save_entry(
        self,
        *,
        telegram_user_id: int,
        input_type: InputType,
        description: str,
        calories: float,
        protein_g: float | None = None,
        fat_g: float | None = None,
        carbs_g: float | None = None,
        source_text: str | None = None,
        photo_file_id: str | None = None,
    ) -> str:
        now = datetime.now(UTC)
        doc = {
            "telegram_user_id": telegram_user_id,
            "input_type": input_type,
            "description": description,
            "calories": calories,
            "protein_g": protein_g,
            "fat_g": fat_g,
            "carbs_g": carbs_g,
            "source_text": source_text,
            "photo_file_id": photo_file_id,
            "logged_at": now,
        }
        logger.info(
            f"Saving food log telegram_user_id={telegram_user_id} input_type={input_type} "
            f"calories={calories}"
        )
        try:
            result = await self._collection.insert_one(doc)
        except Exception:
            logger.exception(f"Failed to save food log telegram_user_id={telegram_user_id}")
            raise
        logger.info(f"Food log saved telegram_user_id={telegram_user_id} calories={calories}")
        return str(result.inserted_id)

    async def get_by_id(self, entry_id: str) -> Optional[dict]:
        return await self._collection.find_one({"_id": ObjectId(entry_id)})

    async def update_entry(
        self,
        entry_id: str,
        *,
        description: str,
        calories: float,
        protein_g: float | None = None,
        fat_g: float | None = None,
        carbs_g: float | None = None,
        source_text: str | None = None,
    ) -> None:
        logger.info(f"Updating food log entry_id={entry_id}")
        await self._collection.update_one(
            {"_id": ObjectId(entry_id)},
            {
                "$set": {
                    "description": description,
                    "calories": calories,
                    "protein_g": protein_g,
                    "fat_g": fat_g,
                    "carbs_g": carbs_g,
                    "source_text": source_text,
                    "corrected_at": datetime.now(UTC),
                }
            },
        )
        logger.info(f"Food log entry updated entry_id={entry_id}")

    async def delete_by_telegram_id(self, telegram_user_id: int) -> None:
        result = await self._collection.delete_many({"telegram_user_id": telegram_user_id})
        logger.info(
            f"Food logs deleted telegram_user_id={telegram_user_id} count={result.deleted_count}"
        )

    async def get_week_summary(self, telegram_user_id: int) -> dict:
        logger.info(f"Fetching week summary telegram_user_id={telegram_user_id}")
        week_start = datetime.now(UTC) - timedelta(days=7)
        cursor = self._collection.find(
            {
                "telegram_user_id": telegram_user_id,
                "logged_at": {"$gte": week_start},
            }
        ).sort("logged_at", 1)

        entries = [entry async for entry in cursor]
        total_calories = sum(entry.get("calories", 0) for entry in entries)
        logger.info(
            f"Week summary fetched telegram_user_id={telegram_user_id} "
            f"entries={len(entries)} total_calories={total_calories}"
        )

        return {
            "entries_count": len(entries),
            "total_calories": total_calories,
            "entries": entries,
        }

    async def get_day_summary(
        self, telegram_user_id: int, *, day: date | None = None
    ) -> dict:
        target_day = day or datetime.now(UTC).date()
        logger.info(f"Fetching day summary telegram_user_id={telegram_user_id} day={target_day}")
        day_start = datetime.combine(target_day, time.min, tzinfo=UTC)
        day_end = day_start + timedelta(days=1)

        cursor = self._collection.find(
            {
                "telegram_user_id": telegram_user_id,
                "logged_at": {"$gte": day_start, "$lt": day_end},
            }
        ).sort("logged_at", 1)

        entries = [entry async for entry in cursor]
        total_calories = sum(entry.get("calories", 0) for entry in entries)
        logger.info(
            f"Day summary fetched telegram_user_id={telegram_user_id} "
            f"entries={len(entries)} total_calories={total_calories}"
        )

        return {
            "entries_count": len(entries),
            "total_calories": total_calories,
            "total_protein_g": sum(entry.get("protein_g", 0) or 0 for entry in entries),
            "total_fat_g": sum(entry.get("fat_g", 0) or 0 for entry in entries),
            "total_carbs_g": sum(entry.get("carbs_g", 0) or 0 for entry in entries),
            "entries": entries,
        }
