"""Chats + chat_memberships repositories."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import Chat, ChatMembership, ChatSettings


class ChatRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_telegram_id(self, telegram_chat_id: int) -> Chat | None:
        stmt = select(Chat).where(Chat.telegram_chat_id == telegram_chat_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get(self, chat_id: int) -> Chat | None:
        return await self._session.get(Chat, chat_id)

    async def upsert(
        self,
        *,
        telegram_chat_id: int,
        title: str | None,
        added_by_user_id: int | None = None,
    ) -> Chat:
        chat = await self.get_by_telegram_id(telegram_chat_id)
        now = datetime.now()
        if chat is None:
            chat = Chat(
                telegram_chat_id=telegram_chat_id,
                title=title,
                added_by_user_id=added_by_user_id,
                is_tracked=True,
                created_at=now,
                updated_at=now,
            )
            self._session.add(chat)
            await self._session.flush()
            # Ensure ChatSettings row exists — keeps UX code simple: it can
            # rely on settings being present for every tracked chat.
            self._session.add(ChatSettings(chat_id=chat.id))
            await self._session.flush()
            return chat
        if title:
            chat.title = title
        chat.updated_at = now
        return chat

    async def set_tracked(self, chat_id: int, *, tracked: bool) -> None:
        chat = await self._session.get(Chat, chat_id)
        if chat is not None:
            chat.is_tracked = tracked
            chat.updated_at = datetime.now()

    async def list_tracked(self) -> list[Chat]:
        stmt = select(Chat).where(Chat.is_tracked.is_(True)).order_by(Chat.id)
        return list((await self._session.execute(stmt)).scalars().all())


class ChatMembershipRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def ensure(self, chat_id: int, user_id: int) -> None:
        stmt = (
            sqlite_insert(ChatMembership)
            .values(chat_id=chat_id, user_id=user_id)
            .on_conflict_do_nothing(index_elements=[ChatMembership.chat_id, ChatMembership.user_id])
        )
        await self._session.execute(stmt)

    async def list_for_chat(self, chat_id: int) -> list[int]:
        stmt = select(ChatMembership.user_id).where(ChatMembership.chat_id == chat_id)
        return [row[0] for row in (await self._session.execute(stmt)).all()]
