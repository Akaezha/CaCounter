from aiogram.types import CallbackQuery, Message

from telegram_bot.config import BotSettings
from app.logger import get_logger

logger = get_logger(__name__)


def authorized_user_id(event: Message | CallbackQuery, settings: BotSettings) -> int | None:
    telegram_user = event.from_user
    if telegram_user is None:
        return None

    allowed_user_ids = settings.allowed_user_ids_set
    if allowed_user_ids and telegram_user.id not in allowed_user_ids:
        logger.warning(f"Rejected update from unauthorized telegram user {telegram_user.id}")
        return None

    return telegram_user.id
