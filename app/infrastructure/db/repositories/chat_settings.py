"""Chat settings repository."""
from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import ChatSettings


class ChatSettingsRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, chat_id: int) -> ChatSettings | None:
        return await self._session.get(ChatSettings, chat_id)

    async def get_or_create(self, chat_id: int) -> ChatSettings:
        existing = await self._session.get(ChatSettings, chat_id)
        if existing is not None:
            return existing
        row = ChatSettings(chat_id=chat_id)
        self._session.add(row)
        await self._session.flush()
        return row
