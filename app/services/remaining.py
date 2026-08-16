from datetime import UTC, datetime

from app.cache.redis_cache import RedisCache
from app.db.food_logs_repo import FoodLogRepository
from app.db.user_profiles_repo import UserProfileRepository
from app.llm.gemini_client import GeminiClient
from app.services.llm_cache import cached_llm_call, make_cache_key
from app.services.nutrition_context import get_remaining_snapshot
from app.logger import get_logger

logger = get_logger(__name__)

NOT_FILLED_MESSAGE = (
    "Fill in “My data” first — can't work out what's left without it."
)


class RemainingService:
    def __init__(
        self,
        user_profiles: UserProfileRepository,
        food_logs: FoodLogRepository,
        gemini: GeminiClient,
        cache: RedisCache,
    ) -> None:
        self._user_profiles = user_profiles
        self._food_logs = food_logs
        self._gemini = gemini
        self._cache = cache

    async def get_remaining_text(self, *, user_id: int) -> str:
        logger.info(f"Computing remaining calories telegram_user_id={user_id}")
        snapshot = await get_remaining_snapshot(user_id, self._user_profiles, self._food_logs)
        if snapshot is None:
            logger.info(f"Profile incomplete, skipping remaining calc telegram_user_id={user_id}")
            return NOT_FILLED_MESSAGE

        day_summary = snapshot.day_summary
        lines = [
            "<b>What I'm eating — today</b>\n",
            f"Eaten: {day_summary['total_calories']:.0f} / {snapshot.effective_target_calories:.0f} kcal",
            f"Left: {snapshot.remaining_calories:.0f} kcal\n",
            f"Protein: {snapshot.remaining_protein_g:.0f} g left",
            f"Fat: {snapshot.remaining_fat_g:.0f} g left",
            f"Carbs: {snapshot.remaining_carbs_g:.0f} g left",
        ]

        if day_summary["entries_count"]:
            lines.append("\n<b>Logged today:</b>")
            for entry in day_summary["entries"]:
                lines.append(f"• {entry.get('description', 'Meal')}")
        else:
            lines.append("\nNo food logged yet today.")

        active_tasks = snapshot.profile.get("active_tasks", [])
        if active_tasks:
            lines.append("\n<b>Active tasks:</b>")
            for task in active_tasks:
                lines.append(f"• {task.get('title')} (−{task.get('burn_kcal', 0):.0f} kcal)")

        logger.info(
            f"Remaining calories computed telegram_user_id={user_id} "
            f"remaining_calories={snapshot.remaining_calories:.0f}"
        )
        return "\n".join(lines)

    async def get_analysis_text(self, *, user_id: int) -> str:
        profile = await self._user_profiles.get_by_telegram_id(user_id)
        if profile is None or profile.get("target_calories") is None:
            return NOT_FILLED_MESSAGE

        week_summary = await self._food_logs.get_week_summary(user_id)
        if week_summary["entries_count"] == 0:
            return "No food logged in the last 7 days — nothing to analyse yet."

        entries = [
            {
                "description": entry.get("description"),
                "calories": entry.get("calories"),
                "protein_g": entry.get("protein_g"),
                "fat_g": entry.get("fat_g"),
                "carbs_g": entry.get("carbs_g"),
            }
            for entry in week_summary["entries"]
        ]
        target_macros = {
            "calories": profile["target_calories"],
            "protein_g": profile["target_protein_g"],
            "fat_g": profile["target_fat_g"],
            "carbs_g": profile["target_carbs_g"],
        }

        iso_week = datetime.now(UTC).isocalendar()
        cache_key = make_cache_key("weekly_analysis", str(user_id), f"{iso_week.year}-{iso_week.week}")

        async def compute() -> str:
            return await self._gemini.analyze_week(
                user_id=user_id, entries=entries, target_macros=target_macros
            )

        analysis = await cached_llm_call(self._cache, key=cache_key, compute=compute)
        logger.info(f"Weekly analysis ready telegram_user_id={user_id}")
        return analysis
