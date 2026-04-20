"""Инжектит общий TaskDetector в data каждого update'а."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

from app.infrastructure.ai import TaskDetector


class DetectorMiddleware(BaseMiddleware):
    def __init__(self, detector: TaskDetector) -> None:
        super().__init__()
        self._detector = detector

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        data["detector"] = self._detector
        return await handler(event, data)
