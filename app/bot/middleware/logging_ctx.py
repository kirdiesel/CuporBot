"""Binds user_id / chat_id / update_id into structlog contextvars for the handler run."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import structlog
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update


def _extract_ids(event: TelegramObject) -> dict[str, Any]:
    ids: dict[str, Any] = {}
    if isinstance(event, Update):
        ids["update_id"] = event.update_id
        for attr in ("message", "edited_message", "callback_query", "my_chat_member"):
            inner = getattr(event, attr, None)
            if inner is None:
                continue
            if getattr(inner, "from_user", None):
                ids["user_id"] = inner.from_user.id
            chat = getattr(inner, "chat", None) or getattr(getattr(inner, "message", None), "chat", None)
            if chat is not None:
                ids["chat_id"] = chat.id
            break
    return ids


class LoggingContextMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(**_extract_ids(event))
        try:
            return await handler(event, data)
        finally:
            structlog.contextvars.clear_contextvars()
