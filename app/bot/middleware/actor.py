"""Upsert the current Telegram user and expose it as `data["actor"]`.

Uses the open session from SessionMiddleware (must be registered before this one).
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import User


def _extract_user(event: TelegramObject) -> dict[str, Any] | None:
    """Best-effort: reach for from_user on common event types."""
    user = getattr(event, "from_user", None)
    if user is None and isinstance(event, Update):
        for attr in ("message", "edited_message", "callback_query", "my_chat_member"):
            inner = getattr(event, attr, None)
            if inner is not None and getattr(inner, "from_user", None):
                user = inner.from_user
                break
    if user is None:
        return None
    return {
        "telegram_user_id": user.id,
        "username": user.username,
        "full_name": user.full_name,
    }


async def _upsert(session: AsyncSession, payload: dict[str, Any]) -> User:
    stmt = select(User).where(User.telegram_user_id == payload["telegram_user_id"])
    row = await session.execute(stmt)
    user = row.scalar_one_or_none()
    now = datetime.now()
    if user is None:
        user = User(
            telegram_user_id=payload["telegram_user_id"],
            username=payload["username"],
            full_name=payload["full_name"],
            first_seen_at=now,
            last_seen_at=now,
        )
        session.add(user)
        await session.flush()
    else:
        user.username = payload["username"] or user.username
        user.full_name = payload["full_name"] or user.full_name
        user.last_seen_at = now
    return user


class ActorMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        session: AsyncSession | None = data.get("session")
        payload = _extract_user(event)
        if session is not None and payload is not None:
            data["actor"] = await _upsert(session, payload)
        return await handler(event, data)
