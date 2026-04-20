"""Messages repository — идемпотентный ingest."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import Message


class MessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_or_create(
        self,
        *,
        chat_id: int,
        telegram_message_id: int,
        sender_user_id: int | None,
        reply_to_message_id: int | None,
        text: str | None,
        raw_payload: dict[str, Any] | None = None,
    ) -> tuple[Message, bool]:
        """Return (message, created). Idempotent on (chat_id, telegram_message_id)."""
        stmt = select(Message).where(
            Message.chat_id == chat_id,
            Message.telegram_message_id == telegram_message_id,
        )
        existing = (await self._session.execute(stmt)).scalar_one_or_none()
        if existing is not None:
            return existing, False
        message = Message(
            chat_id=chat_id,
            telegram_message_id=telegram_message_id,
            sender_user_id=sender_user_id,
            reply_to_message_id=reply_to_message_id,
            text=text,
            raw_payload=raw_payload,
        )
        self._session.add(message)
        await self._session.flush()
        return message, True

    async def get(self, message_id: int) -> Message | None:
        return await self._session.get(Message, message_id)

    async def recent_for_context(
        self,
        *,
        chat_id: int,
        before_message_id: int,
        limit: int = 3,
        window_minutes: int = 3,
    ) -> list[Message]:
        """Последние текстовые сообщения того же чата за окно времени.

        Исключаем текущее сообщение (before_message_id). Берём по id < текущего,
        отсортированные по created_at desc, с фильтром created_at > now - window.
        """
        from datetime import datetime, timedelta
        cutoff = datetime.now() - timedelta(minutes=window_minutes)
        stmt = (
            select(Message)
            .where(
                Message.chat_id == chat_id,
                Message.id < before_message_id,
                Message.created_at >= cutoff,
                Message.text.is_not(None),
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
        )
        rows = list((await self._session.execute(stmt)).scalars().all())
        rows.reverse()   # chronological order
        return rows

    async def get_by_telegram_ref(
        self, *, chat_id: int, telegram_message_id: int,
    ) -> Message | None:
        stmt = select(Message).where(
            Message.chat_id == chat_id,
            Message.telegram_message_id == telegram_message_id,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()
