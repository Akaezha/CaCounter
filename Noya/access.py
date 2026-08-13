from aiogram.types import CallbackQuery, Message

from Noya.config import NoyaSettings
from app.logger import get_logger

logger = get_logger(__name__)


def authorized_noya_chat(event: Message | CallbackQuery, settings: NoyaSettings) -> int | None:
    chat = event.chat if isinstance(event, Message) else event.message.chat
    if chat is None:
        return None

    if chat.id != settings.allowed_chat_id:
        logger.warning(f"Rejected Noya workflow update from unauthorized chat {chat.id}")
        return None

    return chat.id
