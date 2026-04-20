"""Tasks repository.

Все «бизнесовые» изменения статусов идут через `TaskStateService` — тут
только атомарные операции (создание, чтение, смена полей, при соблюдении
правил валидации в сервисном слое).
"""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import OPEN_STATUSES, TaskStatus
from app.infrastructure.db.models import Task


class TaskRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    # ── писательные ──────────────────────────────────────────────────────
    async def create(
        self,
        *,
        chat_id: int,
        source_message_id: int | None,
        author_user_id: int | None,
        assignee_user_id: int | None,
        title: str,
        description: str | None,
        priority: str = "none",
        deadline_at: datetime | None = None,
        detection_confidence: float | None = None,
        created_via: str = "ai_auto",
        topic_signature: str | None = None,
    ) -> Task:
        task = Task(
            chat_id=chat_id,
            source_message_id=source_message_id,
            author_user_id=author_user_id,
            assignee_user_id=assignee_user_id,
            title=title,
            description=description,
            status=TaskStatus.NEW.value,
            priority=priority,
            deadline_at=deadline_at,
            detection_confidence=detection_confidence,
            created_via=created_via,
            topic_signature=topic_signature,
        )
        self._session.add(task)
        await self._session.flush()
        return task

    # ── читательные ──────────────────────────────────────────────────────
    async def get(self, task_id: int) -> Task | None:
        return await self._session.get(Task, task_id)

    async def list_for_assignee(
        self, user_id: int, *, only_open: bool = True
    ) -> list[Task]:
        stmt = select(Task).where(Task.assignee_user_id == user_id)
        if only_open:
            stmt = stmt.where(Task.status.in_([s.value for s in OPEN_STATUSES]))
        stmt = stmt.order_by(Task.created_at.desc())
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_for_author(
        self, user_id: int, *, only_open: bool = True
    ) -> list[Task]:
        stmt = select(Task).where(Task.author_user_id == user_id)
        if only_open:
            stmt = stmt.where(Task.status.in_([s.value for s in OPEN_STATUSES]))
        stmt = stmt.order_by(Task.created_at.desc())
        return list((await self._session.execute(stmt)).scalars().all())

    async def list_for_user_any_role(self, user_id: int) -> list[Task]:
        stmt = (
            select(Task)
            .where(
                or_(Task.assignee_user_id == user_id, Task.author_user_id == user_id),
                Task.status.in_([s.value for s in OPEN_STATUSES]),
            )
            .order_by(Task.created_at.desc())
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def count_open_for_chat(self, chat_id: int) -> int:
        stmt = select(Task).where(
            Task.chat_id == chat_id,
            Task.status.in_([s.value for s in OPEN_STATUSES]),
        )
        result = (await self._session.execute(stmt)).scalars().all()
        return len(result)

    async def find_by_source_message(self, source_message_id: int) -> Task | None:
        """Найти задачу, созданную из указанного сообщения (1:1)."""
        stmt = select(Task).where(Task.source_message_id == source_message_id).limit(1)
        return (await self._session.execute(stmt)).scalar_one_or_none()
