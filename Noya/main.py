import asyncio

from app.config import get_app_settings
from app.logger import setup_logging
from Noya.bot import run_noya_bot


async def main() -> None:
    settings = get_app_settings()
    setup_logging(settings.log_level)
    await run_noya_bot()


if __name__ == "__main__":
    asyncio.run(main())
