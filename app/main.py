import asyncio

from app.config import get_app_settings
from app.logger import get_logger, setup_logging
from telegram_bot.bot import run_bot

logger = get_logger(__name__)


async def main() -> None:
    settings = get_app_settings()
    setup_logging(settings.log_level)
    await run_bot()


if __name__ == "__main__":
    asyncio.run(main())
