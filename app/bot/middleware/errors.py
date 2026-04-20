"""Global error middleware — logs with stack, quiets known Telegram errors."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import structlog
from aiogram import BaseMiddleware
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import CallbackQuery, TelegramObject


log = structlog.get_logger(__name__)


class ErrorMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        try:
            return await handler(event, data)
        except TelegramForbiddenError as exc:
            log.warning("telegram.forbidden", error=str(exc))
            # Caller use-case should react; we swallow here to not crash dispatcher.
            return None
        except TelegramBadRequest as exc:
            # "message is not modified" and similar are not worth a stack trace.
            if "message is not modified" in str(exc).lower():
                log.debug("telegram.bad_request.noop", error=str(exc))
            else:
                log.warning("telegram.bad_request", error=str(exc))
            return None
        except Exception:
            log.exception("handler.unhandled")
            # Callback queries need some response so the spinner disappears.
            if isinstance(event, CallbackQuery):
                try:
                    await event.answer("Что-то сломалось, уже разбираемся.", show_alert=False)
                except Exception:
                    pass
            return None
