from dataclasses import dataclass
from datetime import UTC, datetime

from app.db.food_logs_repo import FoodLogRepository
from app.db.user_profiles_repo import UserProfileRepository
from app.logger import get_logger

logger = get_logger(__name__)


@dataclass(slots=True)
class RemainingSnapshot:
    profile: dict
    day_summary: dict
    effective_target_calories: float
    remaining_calories: float
    remaining_protein_g: float
    remaining_fat_g: float
    remaining_carbs_g: float


def _today_adjustment_kcal(profile: dict) -> float:
    today = datetime.now(UTC).date().isoformat()
    adjustments = profile.get("scheduled_adjustments", [])
    return sum(item.get("delta_kcal", 0) for item in adjustments if item.get("date") == today)


def _active_carry_over_kcal(profile: dict) -> float:
    expires_on = profile.get("carry_over_expires_on")
    if not expires_on:
        return 0.0
    if expires_on < datetime.now(UTC):
        return 0.0
    return profile.get("carry_over_kcal", 0.0)


def can_skip_alcohol_today(profile: dict | None) -> bool:
    if profile is None:
        return False
    if profile.get("alcohol_kcal_per_day", 0.0) <= 0:
        return False
    today = datetime.now(UTC).date().isoformat()
    return profile.get("alcohol_skip_used_on") != today


async def get_remaining_snapshot(
    user_id: int,
    user_profiles: UserProfileRepository,
    food_logs: FoodLogRepository,
) -> RemainingSnapshot | None:
    profile = await user_profiles.get_by_telegram_id(user_id)
    if profile is None or profile.get("target_calories") is None:
        return None

    day_summary = await food_logs.get_day_summary(user_id)

    # scheduled_adjustments are a deficit *increase* (positive = eat less today);
    # carry-over from yesterday's underrun is extra allowance (positive = eat more today).
    effective_target = (
        profile["target_calories"] - _today_adjustment_kcal(profile) + _active_carry_over_kcal(profile)
    )

    return RemainingSnapshot(
        profile=profile,
        day_summary=day_summary,
        effective_target_calories=effective_target,
        remaining_calories=effective_target - day_summary["total_calories"],
        remaining_protein_g=profile["target_protein_g"] - day_summary["total_protein_g"],
        remaining_fat_g=profile["target_fat_g"] - day_summary["total_fat_g"],
        remaining_carbs_g=profile["target_carbs_g"] - day_summary["total_carbs_g"],
    )
