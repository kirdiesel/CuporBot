"""TaskEvent repository — append-only audit log."""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import TaskEventType
from app.infrastructure.db.models import TaskEvent


class TaskEventRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def append(
        self,
        *,
        task_id: int,
        event_type: TaskEventType | str,
        actor_user_id: int | None = None,
        payload: dict[str, Any] | None = None,
    ) -> TaskEvent:
        event = TaskEvent(
            task_id=task_id,
            event_type=event_type.value if isinstance(event_type, TaskEventType) else event_type,
            actor_user_id=actor_user_id,
            payload=payload,
        )
        self._session.add(event)
        await self._session.flush()
        return event

    async def list_for_task(self, task_id: int) -> list[TaskEvent]:
        stmt = (
            select(TaskEvent)
            .where(TaskEvent.task_id == task_id)
            .order_by(TaskEvent.created_at, TaskEvent.id)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def latest(
        self, *, task_id: int, event_type: TaskEventType | str,
    ) -> TaskEvent | None:
        et = event_type.value if isinstance(event_type, TaskEventType) else event_type
        stmt = (
            select(TaskEvent)
            .where(TaskEvent.task_id == task_id, TaskEvent.event_type == et)
            .order_by(TaskEvent.created_at.desc(), TaskEvent.id.desc())
            .limit(1)
        )
        return (await self._session.execute(stmt)).scalar_one_or_none()
