"""TaskStateService — единственный авторитет по смене статуса задачи.

Контракт (SPEC §2.3):
- любая смена статуса = одна транзакция, содержащая и UPDATE tasks.status,
  и запись TaskEvent;
- проверяется матрица переходов из `app.domain.task.TRANSITIONS`;
- проверяются права актёра (автор / исполнитель / системное действие);
- возвращает (new_status, event) либо поднимает `DomainError`.

Use-case'ы (create.py, dispatch.py, accept.py и т. д.) дергают только
методы этого сервиса — никаких «голых» UPDATE status в других местах.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import TaskEventType, TaskStatus, can_transition
from app.infrastructure.db.models import Task
from app.infrastructure.db.repositories import TaskEventRepository, TaskRepository


class DomainError(Exception):
    """Base for any business-rule violation raised by use-cases."""


class InvalidTransitionError(DomainError):
    pass


class PermissionDeniedError(DomainError):
    pass


@dataclass(slots=True)
class TransitionResult:
    task: Task
    previous_status: TaskStatus
    new_status: TaskStatus


class TaskStateService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._tasks = TaskRepository(session)
        self._events = TaskEventRepository(session)

    # ── low-level (вызывается только из высокоуровневых методов ниже) ────
    async def _apply_transition(
        self,
        *,
        task: Task,
        target: TaskStatus,
        event_type: TaskEventType,
        actor_user_id: int | None,
        payload: dict[str, Any] | None = None,
    ) -> TransitionResult:
        previous = TaskStatus(task.status)
        if previous == target:
            # идемпотентность — возвращаем без обновления / события
            return TransitionResult(task=task, previous_status=previous, new_status=previous)
        if not can_transition(previous, target):
            raise InvalidTransitionError(
                f"Task #{task.id}: {previous.value} → {target.value} not allowed"
            )
        task.status = target.value
        task.updated_at = datetime.now()
        if target == TaskStatus.CLOSED or target in (TaskStatus.CANCELED, TaskStatus.DECLINED):
            task.completed_at = datetime.now()
        await self._events.append(
            task_id=task.id,
            event_type=event_type,
            actor_user_id=actor_user_id,
            payload=payload,
        )
        return TransitionResult(task=task, previous_status=previous, new_status=target)

    # ── высокоуровневые команды ──────────────────────────────────────────
    async def record_created(
        self,
        *,
        task: Task,
        actor_user_id: int | None,
        payload: dict[str, Any] | None = None,
    ) -> None:
        """Append TASK_CREATED event — статус уже NEW (создан репозиторием)."""
        await self._events.append(
            task_id=task.id,
            event_type=TaskEventType.TASK_CREATED,
            actor_user_id=actor_user_id,
            payload=payload,
        )

    async def mark_sent(
        self,
        *,
        task_id: int,
        actor_user_id: int | None,
        payload: dict[str, Any] | None = None,
    ) -> TransitionResult:
        """NEW → SENT (карточка доставлена исполнителю)."""
        task = await self._require(task_id)
        return await self._apply_transition(
            task=task,
            target=TaskStatus.SENT,
            event_type=TaskEventType.TASK_SENT,
            actor_user_id=actor_user_id,
            payload=payload,
        )

    async def record_dispatch_failed(
        self,
        *,
        task_id: int,
        actor_user_id: int | None,
        reason: str,
    ) -> None:
        """Не переход статуса — просто событие TASK_DISPATCH_FAILED."""
        await self._events.append(
            task_id=task_id,
            event_type=TaskEventType.TASK_DISPATCH_FAILED,
            actor_user_id=actor_user_id,
            payload={"reason": reason},
        )

    async def accept(
        self,
        *,
        task_id: int,
        actor_user_id: int,
    ) -> TransitionResult:
        """SENT/NEW → IN_PROGRESS. Только назначенный исполнитель."""
        task = await self._require(task_id)
        self._require_role(task, actor_user_id, role="assignee")
        return await self._apply_transition(
            task=task,
            target=TaskStatus.IN_PROGRESS,
            event_type=TaskEventType.TASK_ACCEPTED,
            actor_user_id=actor_user_id,
        )

    async def decline(
        self,
        *,
        task_id: int,
        actor_user_id: int,
        reason: str | None = None,
    ) -> TransitionResult:
        """any open → DECLINED. Только назначенный исполнитель."""
        task = await self._require(task_id)
        self._require_role(task, actor_user_id, role="assignee")
        return await self._apply_transition(
            task=task,
            target=TaskStatus.DECLINED,
            event_type=TaskEventType.TASK_DECLINED,
            actor_user_id=actor_user_id,
            payload={"reason": reason} if reason else None,
        )

    async def submit(
        self,
        *,
        task_id: int,
        actor_user_id: int,
        note: str | None = None,
    ) -> TransitionResult:
        """IN_PROGRESS/REWORK → AWAITING_ACCEPTANCE. Только исполнитель."""
        task = await self._require(task_id)
        self._require_role(task, actor_user_id, role="assignee")
        return await self._apply_transition(
            task=task,
            target=TaskStatus.AWAITING_ACCEPTANCE,
            event_type=TaskEventType.TASK_SUBMITTED,
            actor_user_id=actor_user_id,
            payload={"note": note} if note else None,
        )

    async def close(
        self,
        *,
        task_id: int,
        actor_user_id: int,
    ) -> TransitionResult:
        """AWAITING_ACCEPTANCE → CLOSED. Только автор."""
        task = await self._require(task_id)
        self._require_role(task, actor_user_id, role="author")
        return await self._apply_transition(
            task=task,
            target=TaskStatus.CLOSED,
            event_type=TaskEventType.TASK_CLOSED,
            actor_user_id=actor_user_id,
        )

    async def request_rework(
        self,
        *,
        task_id: int,
        actor_user_id: int,
        comment: str,
    ) -> TransitionResult:
        """AWAITING_ACCEPTANCE → REWORK. Только автор. Комментарий обязателен."""
        task = await self._require(task_id)
        self._require_role(task, actor_user_id, role="author")
        if not comment.strip():
            raise DomainError("Rework comment is required")
        return await self._apply_transition(
            task=task,
            target=TaskStatus.REWORK,
            event_type=TaskEventType.TASK_REWORK_REQUESTED,
            actor_user_id=actor_user_id,
            payload={"comment": comment},
        )

    async def cancel(
        self,
        *,
        task_id: int,
        actor_user_id: int,
        reason: str | None = None,
    ) -> TransitionResult:
        """any open → CANCELED. Только автор."""
        task = await self._require(task_id)
        self._require_role(task, actor_user_id, role="author")
        return await self._apply_transition(
            task=task,
            target=TaskStatus.CANCELED,
            event_type=TaskEventType.TASK_CANCELED,
            actor_user_id=actor_user_id,
            payload={"reason": reason} if reason else None,
        )

    # ── helpers ──────────────────────────────────────────────────────────
    async def _require(self, task_id: int) -> Task:
        task = await self._tasks.get(task_id)
        if task is None:
            raise DomainError(f"Task #{task_id} not found")
        return task

    @staticmethod
    def _require_role(task: Task, actor_user_id: int, *, role: str) -> None:
        if role == "author" and task.author_user_id != actor_user_id:
            raise PermissionDeniedError(
                f"Only the author can perform this on #{task.id}"
            )
        if role == "assignee" and task.assignee_user_id != actor_user_id:
            raise PermissionDeniedError(
                f"Only the assignee can perform this on #{task.id}"
            )
