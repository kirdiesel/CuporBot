"""Журнал отправленных напоминаний (идемпотентность через UNIQUE)."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import SentReminder


class SentReminderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def mark_if_new(self, *, task_id: int, reminder_key: str) -> bool:
        """Вставить запись, если её ещё нет. Возвращает True, если это
        первая отправка (можно слать)."""
        stmt = (
            sqlite_insert(SentReminder)
            .values(task_id=task_id, reminder_key=reminder_key)
            .on_conflict_do_nothing(index_elements=[SentReminder.task_id, SentReminder.reminder_key])
        )
        res = await self._session.execute(stmt)
        return (res.rowcount or 0) > 0

    async def was_sent(self, *, task_id: int, reminder_key: str) -> bool:
        stmt = select(SentReminder.id).where(
            SentReminder.task_id == task_id,
            SentReminder.reminder_key == reminder_key,
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None
