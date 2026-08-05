import asyncio

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.cache.redis_cache import RedisCache
from app.config import AppSettings, get_app_settings
from app.db.food_logs_repo import FoodLogRepository
from app.db.mongo import MongoDatabase
from app.db.user_profiles_repo import UserProfileRepository
from app.llm.configs import make_gemini_config
from app.llm.gemini_client import GeminiClient
from app.services.coach import CoachService
from app.services.food_log import FoodLogService
from app.services.remaining import RemainingService
from app.services.weekly_reminder_scheduler import run_weekly_reminder_loop
from telegram_bot.config import BotSettings, get_bot_settings
from telegram_bot.handlers import build_router
from telegram_bot.logging_middleware import UpdateLoggingMiddleware
from app.logger import get_logger

logger = get_logger(__name__)


def create_bot(bot_settings: BotSettings) -> Bot:
    return Bot(
        token=bot_settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def create_dispatcher() -> Dispatcher:
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.message.middleware(UpdateLoggingMiddleware())
    dispatcher.callback_query.middleware(UpdateLoggingMiddleware())
    dispatcher.include_router(build_router())
    return dispatcher


async def run_bot() -> None:
    bot_settings = get_bot_settings()
    app_settings = get_app_settings()

    mongo = MongoDatabase(app_settings.mongo.uri, app_settings.mongo.db)
    await mongo.ping()
    await mongo.create_indexes()

    cache = RedisCache(app_settings.redis.uri, app_settings.redis.key_prefix)
    await cache.ping()

    gemini = GeminiClient(make_gemini_config(app_settings))

    user_profiles = UserProfileRepository(mongo.db.user_profiles)
    food_logs = FoodLogRepository(mongo.db.food_logs)

    food_log_service = FoodLogService(gemini, food_logs, user_profiles)
    coach_service = CoachService(gemini, food_logs, user_profiles, cache)
    remaining_service = RemainingService(user_profiles, food_logs, gemini, cache)

    bot = create_bot(bot_settings)
    dispatcher = create_dispatcher()

    dispatcher["bot_settings"] = bot_settings
    dispatcher["app_settings"] = app_settings
    dispatcher["user_profile_repo"] = user_profiles
    dispatcher["food_logs"] = food_logs
    dispatcher["food_log_service"] = food_log_service
    dispatcher["coach_service"] = coach_service
    dispatcher["remaining_service"] = remaining_service
    dispatcher["gemini_client"] = gemini

    reminder_task = asyncio.create_task(
        run_weekly_reminder_loop(
            bot=bot,
            user_profiles=user_profiles,
            food_logs=food_logs,
            gemini=gemini,
            cache=cache,
        )
    )

    try:
        logger.info("Starting Telegram polling")
        await bot.delete_webhook(drop_pending_updates=True)
        await dispatcher.start_polling(
            bot,
            polling_timeout=bot_settings.polling_timeout,
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
    finally:
        logger.info("Shutting down")
        reminder_task.cancel()
        try:
            await reminder_task
        except asyncio.CancelledError:
            pass
        await bot.session.close()
        await cache.close()
        await mongo.close()
