from datetime import UTC, datetime, timedelta
from typing import Literal, Optional

from pymongo.asynchronous.collection import AsyncCollection

from app.logger import get_logger

logger = get_logger(__name__)

Sex = Literal["male", "female"]
ActivityLevel = Literal["low", "medium", "high"]
AlcoholType = Literal["beer", "wine", "spirits"]

REQUIRED_FIELDS = (
    "sex",
    "height_cm",
    "weight_kg",
    "age",
    "activity_level",
    "target_weight_kg",
    "target_calories",
)

WEEK_DURATION = timedelta(days=7)


class UserProfileRepository:
    def __init__(self, collection: AsyncCollection) -> None:
        self._collection = collection

    async def get_by_telegram_id(self, telegram_user_id: int) -> Optional[dict]:
        logger.info(f"Fetching user profile telegram_user_id={telegram_user_id}")
        profile = await self._collection.find_one({"telegram_user_id": telegram_user_id})
        logger.info(
            f"User profile fetched telegram_user_id={telegram_user_id} found={profile is not None}"
        )
        return profile

    async def is_complete(self, telegram_user_id: int) -> bool:
        profile = await self.get_by_telegram_id(telegram_user_id)
        if profile is None:
            return False
        return all(profile.get(field) is not None for field in REQUIRED_FIELDS)

    async def save_onboarding_result(
        self,
        *,
        telegram_user_id: int,
        sex: Sex,
        height_cm: float,
        weight_kg: float,
        age: int,
        activity_level: ActivityLevel,
        target_weight_kg: float,
        alcohol_types: list[AlcoholType],
        alcohol_frequency_per_week: float,
        alcohol_volume_ml: float,
        alcohol_kcal_per_day: float,
        alcohol_was_clamped: bool,
        bmr: float,
        tdee: float,
        maintenance_calories: float,
        deficit_kcal_per_day: float,
        target_calories: float,
        target_protein_g: float,
        target_fat_g: float,
        target_carbs_g: float,
        deficit_was_clamped: bool = False,
        safe_floor_calories: float = 0.0,
    ) -> None:
        now = datetime.now(UTC)
        set_fields = {
            "sex": sex,
            "height_cm": height_cm,
            "weight_kg": weight_kg,
            "age": age,
            "activity_level": activity_level,
            "target_weight_kg": target_weight_kg,
            "alcohol_types": alcohol_types,
            "alcohol_frequency_per_week": alcohol_frequency_per_week,
            "alcohol_volume_ml": alcohol_volume_ml,
            "alcohol_kcal_per_day": alcohol_kcal_per_day,
            "alcohol_was_clamped": alcohol_was_clamped,
            "bmr": bmr,
            "tdee": tdee,
            "maintenance_calories": maintenance_calories,
            "deficit_kcal_per_day": deficit_kcal_per_day,
            "target_calories": target_calories,
            "target_protein_g": target_protein_g,
            "target_fat_g": target_fat_g,
            "target_carbs_g": target_carbs_g,
            "deficit_was_clamped": deficit_was_clamped,
            "safe_floor_calories": safe_floor_calories,
            "expires_on": now + WEEK_DURATION,
            "weight_reminder_sent_at": None,
            "carry_over_kcal": 0.0,
            "carry_over_expires_on": None,
            "active_tasks": [],
            "scheduled_adjustments": [],
            "pending_overrun_choice": False,
            "updated_at": now,
        }

        logger.info(f"Saving onboarding result telegram_user_id={telegram_user_id}")
        try:
            await self._collection.update_one(
                {"telegram_user_id": telegram_user_id},
                {
                    "$set": set_fields,
                    "$setOnInsert": {"created_at": now},
                },
                upsert=True,
            )
        except Exception:
            logger.exception(f"Failed to save onboarding result telegram_user_id={telegram_user_id}")
            raise
        logger.info(f"Onboarding result saved telegram_user_id={telegram_user_id}")

    async def update_weight(
        self,
        *,
        telegram_user_id: int,
        weight_kg: float,
        bmr: float,
        tdee: float,
        maintenance_calories: float,
        target_calories: float,
        target_protein_g: float,
        target_fat_g: float,
        target_carbs_g: float,
        deficit_was_clamped: bool = False,
        safe_floor_calories: float = 0.0,
    ) -> None:
        now = datetime.now(UTC)
        await self._collection.update_one(
            {"telegram_user_id": telegram_user_id},
            {
                "$set": {
                    "weight_kg": weight_kg,
                    "bmr": bmr,
                    "tdee": tdee,
                    "maintenance_calories": maintenance_calories,
                    "target_calories": target_calories,
                    "target_protein_g": target_protein_g,
                    "target_fat_g": target_fat_g,
                    "target_carbs_g": target_carbs_g,
                    "deficit_was_clamped": deficit_was_clamped,
                    "safe_floor_calories": safe_floor_calories,
                    "expires_on": now + WEEK_DURATION,
                    "weight_reminder_sent_at": None,
                    "updated_at": now,
                }
            },
        )
        logger.info(f"Weight updated telegram_user_id={telegram_user_id} weight_kg={weight_kg}")

    async def set_pending_overrun_choice(self, telegram_user_id: int, value: bool) -> None:
        await self._collection.update_one(
            {"telegram_user_id": telegram_user_id},
            {"$set": {"pending_overrun_choice": value, "updated_at": datetime.now(UTC)}},
        )

    async def add_active_task(self, telegram_user_id: int, task: dict) -> None:
        await self._collection.update_one(
            {
                "telegram_user_id": telegram_user_id,
                "active_tasks.code": {"$ne": task.get("code")},
            },
            {
                "$push": {"active_tasks": task},
                "$set": {"updated_at": datetime.now(UTC)},
            },
        )
        logger.info(f"Active task added telegram_user_id={telegram_user_id} code={task.get('code')}")

    async def remove_active_task(self, telegram_user_id: int, code: str) -> Optional[dict]:
        profile = await self.get_by_telegram_id(telegram_user_id)
        if profile is None:
            return None
        task = next((t for t in profile.get("active_tasks", []) if t.get("code") == code), None)
        if task is None:
            return None
        await self._collection.update_one(
            {"telegram_user_id": telegram_user_id},
            {
                "$pull": {"active_tasks": {"code": code}},
                "$set": {"updated_at": datetime.now(UTC)},
            },
        )
        logger.info(f"Active task removed telegram_user_id={telegram_user_id} code={code}")
        return task

    async def set_alcohol_skip_used(self, telegram_user_id: int, *, date: str) -> None:
        await self._collection.update_one(
            {"telegram_user_id": telegram_user_id},
            {
                "$set": {
                    "alcohol_skip_used_on": date,
                    "updated_at": datetime.now(UTC),
                }
            },
        )
        logger.info(f"Alcohol skip compensation used telegram_user_id={telegram_user_id} date={date}")

    async def add_scheduled_adjustment(
        self, telegram_user_id: int, *, date: str, delta_kcal: float
    ) -> None:
        await self._collection.update_one(
            {"telegram_user_id": telegram_user_id},
            {
                "$push": {"scheduled_adjustments": {"date": date, "delta_kcal": delta_kcal}},
                "$set": {"updated_at": datetime.now(UTC)},
            },
        )
        logger.info(
            f"Scheduled adjustment added telegram_user_id={telegram_user_id} "
            f"date={date} delta_kcal={delta_kcal}"
        )

    async def set_carry_over(
        self, telegram_user_id: int, *, kcal: float, expires_on: datetime | None
    ) -> None:
        await self._collection.update_one(
            {"telegram_user_id": telegram_user_id},
            {
                "$set": {
                    "carry_over_kcal": kcal,
                    "carry_over_expires_on": expires_on,
                    "updated_at": datetime.now(UTC),
                }
            },
        )

    async def set_weight_reminder_sent(self, telegram_user_id: int) -> None:
        await self._collection.update_one(
            {"telegram_user_id": telegram_user_id},
            {"$set": {"weight_reminder_sent_at": datetime.now(UTC)}},
        )

    async def delete_by_telegram_id(self, telegram_user_id: int) -> None:
        await self._collection.delete_one({"telegram_user_id": telegram_user_id})
        logger.info(f"User profile deleted telegram_user_id={telegram_user_id}")

    async def get_users_with_expired_reminder(self, now: datetime) -> list[dict]:
        cursor = self._collection.find({"expires_on": {"$lt": now}})
        candidates = [user async for user in cursor]
        due = [
            user
            for user in candidates
            if user.get("weight_reminder_sent_at") is None
            or user["weight_reminder_sent_at"] < user["expires_on"]
        ]
        logger.info(f"Users with expired weight reminder: {len(due)}")
        return due
