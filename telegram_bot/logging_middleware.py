import time
from typing import Any, Awaitable, Callable

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.logger import get_logger

logger = get_logger(__name__)


class UpdateLoggingMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        description = _describe_event(event)
        user_id = _extract_user_id(event)

        logger.info(f"Update received user_id={user_id} {description}")
        started_at = time.monotonic()
        try:
            result = await handler(event, data)
        except Exception:
            duration_ms = (time.monotonic() - started_at) * 1000
            logger.exception(
                f"Update handling failed user_id={user_id} {description} duration_ms={duration_ms:.0f}"
            )
            raise

        duration_ms = (time.monotonic() - started_at) * 1000
        logger.info(
            f"Update handled user_id={user_id} {description} duration_ms={duration_ms:.0f}"
        )
        return result


def _extract_user_id(event: TelegramObject) -> int | None:
    if isinstance(event, (Message, CallbackQuery)) and event.from_user:
        return event.from_user.id
    return None


def _describe_event(event: TelegramObject) -> str:
    if isinstance(event, CallbackQuery):
        return f"callback={event.data!r}"
    if isinstance(event, Message):
        if event.text:
            return f"message text={event.text[:50]!r}"
        if event.photo:
            return "message photo"
        return f"message type={event.content_type}"
    return f"update={type(event).__name__}"
