"""Users repository."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import User


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_telegram_id(self, telegram_user_id: int) -> User | None:
        stmt = select(User).where(User.telegram_user_id == telegram_user_id)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get(self, user_id: int) -> User | None:
        return await self._session.get(User, user_id)

    async def upsert(
        self,
        *,
        telegram_user_id: int,
        username: str | None,
        full_name: str | None,
    ) -> User:
        """Create user on first sight, update name fields on every subsequent call."""
        user = await self.get_by_telegram_id(telegram_user_id)
        now = datetime.now()
        if user is None:
            user = User(
                telegram_user_id=telegram_user_id,
                username=username,
                full_name=full_name,
                first_seen_at=now,
                last_seen_at=now,
            )
            self._session.add(user)
            await self._session.flush()
            return user
        if username:
            user.username = username
        if full_name:
            user.full_name = full_name
        user.last_seen_at = now
        return user

    async def mark_blocked(self, telegram_user_id: int, *, blocked: bool = True) -> None:
        user = await self.get_by_telegram_id(telegram_user_id)
        if user is not None:
            user.is_bot_blocked = blocked
