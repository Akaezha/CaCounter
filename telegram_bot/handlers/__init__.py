from aiogram import Router

from telegram_bot.handlers import coach, fallback, food_log, profile, remaining, start, tasks


def build_router() -> Router:
    router = Router(name=__name__)
    router.include_router(start.router)
    router.include_router(profile.router)
    router.include_router(coach.router)
    router.include_router(remaining.router)
    router.include_router(tasks.router)
    router.include_router(food_log.router)
    router.include_router(fallback.router)
    return router
