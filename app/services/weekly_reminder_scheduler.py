import asyncio
from datetime import UTC, datetime

from aiogram import Bot

from app.cache.redis_cache import RedisCache
from app.db.food_logs_repo import FoodLogRepository
from app.db.user_profiles_repo import UserProfileRepository
from app.llm.gemini_client import GeminiClient
from app.services.llm_cache import cached_llm_call, make_cache_key
from app.logger import get_logger

logger = get_logger(__name__)

DEFAULT_INTERVAL_SECONDS = 3600


async def run_weekly_reminder_loop(
    *,
    bot: Bot,
    user_profiles: UserProfileRepository,
    food_logs: FoodLogRepository,
    gemini: GeminiClient,
    cache: RedisCache,
    interval_seconds: int = DEFAULT_INTERVAL_SECONDS,
) -> None:
    logger.info(f"Weekly reminder loop started interval_seconds={interval_seconds}")
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            await _check_and_notify_due_users(
                bot=bot, user_profiles=user_profiles, food_logs=food_logs, gemini=gemini, cache=cache
            )
        except Exception:
            logger.exception("Weekly reminder loop iteration failed")


async def _check_and_notify_due_users(
    *,
    bot: Bot,
    user_profiles: UserProfileRepository,
    food_logs: FoodLogRepository,
    gemini: GeminiClient,
    cache: RedisCache,
) -> None:
    due_users = await user_profiles.get_users_with_expired_reminder(datetime.now(UTC))
    logger.info(f"Weekly reminder check: {len(due_users)} users due")

    for profile in due_users:
        telegram_user_id = profile["telegram_user_id"]
        try:
            await _notify_user(
                bot=bot,
                profile=profile,
                food_logs=food_logs,
                gemini=gemini,
                cache=cache,
            )
            await user_profiles.set_weight_reminder_sent(telegram_user_id)
        except Exception:
            logger.exception(f"Failed to notify user telegram_user_id={telegram_user_id}")


async def _notify_user(
    *, bot: Bot, profile: dict, food_logs: FoodLogRepository, gemini: GeminiClient, cache: RedisCache
) -> None:
    telegram_user_id = profile["telegram_user_id"]

    week_summary = await food_logs.get_week_summary(telegram_user_id)
    analysis_text = ""
    if week_summary["entries_count"] > 0:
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
        cache_key = make_cache_key(
            "weekly_analysis", str(telegram_user_id), f"{iso_week.year}-{iso_week.week}"
        )

        async def compute() -> str:
            return await gemini.analyze_week(
                user_id=telegram_user_id, entries=entries, target_macros=target_macros
            )

        analysis_text = await cached_llm_call(cache, key=cache_key, compute=compute)

    text = (
        "⏰ <b>Time to update your weight</b>\n\n"
        "It's been a week since your last update — tap “My data” → “Update weight” "
        "to keep your calorie budget accurate."
    )
    if analysis_text:
        text += f"\n\n<b>Your week in review:</b>\n{analysis_text}"

    await bot.send_message(telegram_user_id, text)
    logger.info(f"Weekly reminder sent telegram_user_id={telegram_user_id}")
