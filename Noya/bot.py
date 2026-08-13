from aiogram import Bot, Dispatcher, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from app.cache.redis_cache import RedisCache
from app.config import get_app_settings
from app.db.mongo import MongoDatabase
from Noya import handlers
from Noya.client import NoyaClient
from Noya.config import NoyaSettings, get_noya_settings
from Noya.db import NoyaWorkflowRepository
from Noya.logger import NoyaTelegramLogger
from Noya.redis_lock import NoyaWorkflowLock
from app.logger import get_logger

logger = get_logger(__name__)


def create_bot(settings: NoyaSettings) -> Bot:
    return Bot(
        token=settings.bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def build_router() -> Router:
    router = Router(name=__name__)
    router.include_router(handlers.router)
    return router


def create_dispatcher() -> Dispatcher:
    dispatcher = Dispatcher(storage=MemoryStorage())
    dispatcher.include_router(build_router())
    return dispatcher


async def run_noya_bot() -> None:
    noya_settings = get_noya_settings()
    app_settings = get_app_settings()

    mongo = MongoDatabase(app_settings.mongo.uri, app_settings.mongo.db)
    await mongo.ping()

    cache = RedisCache(app_settings.redis.uri, noya_settings.redis_key_prefix)
    await cache.ping()

    noya_client = NoyaClient(noya_settings)
    noya_repository = NoyaWorkflowRepository(mongo.db[noya_settings.mongo_collection])
    noya_lock = NoyaWorkflowLock(cache)
    noya_tg_logger = NoyaTelegramLogger(noya_settings.log_bot_token, noya_settings.log_chat_id)

    bot = create_bot(noya_settings)
    dispatcher = create_dispatcher()

    dispatcher["noya_settings"] = noya_settings
    dispatcher["noya_client"] = noya_client
    dispatcher["noya_repository"] = noya_repository
    dispatcher["noya_lock"] = noya_lock
    dispatcher["noya_tg_logger"] = noya_tg_logger

    try:
        logger.info("Starting Noya bot polling")
        await bot.delete_webhook(drop_pending_updates=True)
        await dispatcher.start_polling(
            bot,
            polling_timeout=noya_settings.polling_timeout,
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
    finally:
        logger.info("Shutting down Noya bot")
        await bot.session.close()
        await cache.close()
        await mongo.close()
