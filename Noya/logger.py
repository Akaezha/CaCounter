import json
import re

import aiohttp

from app.logger import get_logger

logger = get_logger(__name__)

_MAX_MESSAGE_LENGTH = 3800

_SPECIALS = r"\\_*\[\]\(\)~`>#+\-=\|{}\.\!<>:"


def _safe_markdown(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"<[^>]*>", "", text)
    return "".join("\\" + c if c in _SPECIALS else c for c in text)


class NoyaTelegramLogger:
    """Sends Noya workflow pipeline events/errors to a dedicated Telegram log chat.

    Adapted from the project's existing Telegram log-sender pattern, but async-native
    (no thread/event-loop juggling) since this module always runs inside aiogram's loop.
    """

    def __init__(self, token: str, chat_id: int) -> None:
        self._token = token
        self._chat_id = chat_id
        self._enabled = bool(token) and bool(chat_id)

    async def info(self, header: str, payload: dict | None = None) -> None:
        await self._send(header, payload)

    async def error(self, header: str, payload: dict | None = None) -> None:
        await self._send(f"\U0001F6A8 {header}", payload)

    async def _send(self, header: str, payload: dict | None) -> None:
        if not self._enabled:
            return

        json_text = json.dumps(payload, ensure_ascii=False, indent=2) if payload else ""
        md_header = _safe_markdown(header)

        if json_text:
            safe_block = json_text.replace("`", "\\`")
            message = f"{md_header}\n\n```json\n{safe_block}\n```"
        else:
            message = md_header

        if len(message) <= _MAX_MESSAGE_LENGTH:
            sent = await self._post_markdown(message)
            if sent:
                return

        await self._post_plain(f"{header}\n\n{json_text}" if json_text else header)

    async def _post_markdown(self, message: str) -> bool:
        url = f"https://api.telegram.org/bot{self._token}/sendMessage"
        payload = {"chat_id": self._chat_id, "text": message, "parse_mode": "MarkdownV2"}
        try:
            timeout = aiohttp.ClientTimeout(total=10)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                resp = await session.post(url, json=payload)
                return resp.status == 200
        except Exception:
            logger.exception("Failed to send Noya markdown log message")
            return False

    async def _post_plain(self, message: str) -> None:
        url = f"https://api.telegram.org/bot{self._token}/sendMessage"
        payload = {"chat_id": self._chat_id, "text": message}
        try:
            timeout = aiohttp.ClientTimeout(total=10)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                await session.post(url, json=payload)
        except Exception:
            logger.exception("Failed to send Noya plain log message")
