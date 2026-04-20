"""TaskStateService — матрица переходов, guard'ы актёров, идемпотентность."""
from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.tasks.state_service import (
    InvalidTransitionError,
    PermissionDeniedError,
    TaskStateService,
)
from app.domain import TaskEventType, TaskStatus
from app.infrastructure.db.models import Chat, Task, User


async def _seed(db_session: AsyncSession) -> tuple[Chat, User, User, Task]:
    chat = Chat(telegram_chat_id=-100500, title="T")
    author = User(telegram_user_id=1, username="a", full_name="Author")
    assignee = User(telegram_user_id=2, username="b", full_name="Assignee")
    db_session.add_all([chat, author, assignee])
    await db_session.flush()
    task = Task(
        chat_id=chat.id,
        author_user_id=author.id,
        assignee_user_id=assignee.id,
        title="Do thing",
        status=TaskStatus.NEW.value,
    )
    db_session.add(task)
    await db_session.flush()
    return chat, author, assignee, task


async def test_happy_path_full_cycle(db_session: AsyncSession) -> None:
    _, author, assignee, task = await _seed(db_session)
    svc = TaskStateService(db_session)

    await svc.record_created(task=task, actor_user_id=author.id)
    r1 = await svc.mark_sent(task_id=task.id, actor_user_id=None)
    assert r1.new_status == TaskStatus.SENT

    r2 = await svc.accept(task_id=task.id, actor_user_id=assignee.id)
    assert r2.new_status == TaskStatus.IN_PROGRESS

    r3 = await svc.submit(task_id=task.id, actor_user_id=assignee.id, note="done")
    assert r3.new_status == TaskStatus.AWAITING_ACCEPTANCE

    r4 = await svc.close(task_id=task.id, actor_user_id=author.id)
    assert r4.new_status == TaskStatus.CLOSED
    assert task.completed_at is not None


async def test_rework_loop(db_session: AsyncSession) -> None:
    _, author, assignee, task = await _seed(db_session)
    svc = TaskStateService(db_session)
    await svc.mark_sent(task_id=task.id, actor_user_id=None)
    await svc.accept(task_id=task.id, actor_user_id=assignee.id)
    await svc.submit(task_id=task.id, actor_user_id=assignee.id)

    r = await svc.request_rework(task_id=task.id, actor_user_id=author.id, comment="fix")
    assert r.new_status == TaskStatus.REWORK

    # Разрешаем повторный submit из REWORK
    r2 = await svc.submit(task_id=task.id, actor_user_id=assignee.id)
    assert r2.new_status == TaskStatus.AWAITING_ACCEPTANCE

    r3 = await svc.close(task_id=task.id, actor_user_id=author.id)
    assert r3.new_status == TaskStatus.CLOSED


async def test_assignee_cannot_close(db_session: AsyncSession) -> None:
    _, _, assignee, task = await _seed(db_session)
    svc = TaskStateService(db_session)
    await svc.mark_sent(task_id=task.id, actor_user_id=None)
    await svc.accept(task_id=task.id, actor_user_id=assignee.id)
    await svc.submit(task_id=task.id, actor_user_id=assignee.id)

    with pytest.raises(PermissionDeniedError):
        await svc.close(task_id=task.id, actor_user_id=assignee.id)


async def test_author_cannot_accept(db_session: AsyncSession) -> None:
    _, author, _, task = await _seed(db_session)
    svc = TaskStateService(db_session)
    await svc.mark_sent(task_id=task.id, actor_user_id=None)

    with pytest.raises(PermissionDeniedError):
        await svc.accept(task_id=task.id, actor_user_id=author.id)


async def test_invalid_transition_rejected(db_session: AsyncSession) -> None:
    _, author, _, task = await _seed(db_session)
    svc = TaskStateService(db_session)
    # NEW → CLOSED напрямую нельзя
    with pytest.raises(InvalidTransitionError):
        await svc.close(task_id=task.id, actor_user_id=author.id)


async def test_rework_requires_comment(db_session: AsyncSession) -> None:
    _, author, assignee, task = await _seed(db_session)
    svc = TaskStateService(db_session)
    await svc.mark_sent(task_id=task.id, actor_user_id=None)
    await svc.accept(task_id=task.id, actor_user_id=assignee.id)
    await svc.submit(task_id=task.id, actor_user_id=assignee.id)

    from app.application.tasks.state_service import DomainError
    with pytest.raises(DomainError):
        await svc.request_rework(task_id=task.id, actor_user_id=author.id, comment="   ")


async def test_idempotent_same_status(db_session: AsyncSession) -> None:
    _, _, _, task = await _seed(db_session)
    svc = TaskStateService(db_session)
    r1 = await svc.mark_sent(task_id=task.id, actor_user_id=None)
    # Повтор не должен упасть и не должен сгенерировать ещё одно TASK_SENT
    r2 = await svc.mark_sent(task_id=task.id, actor_user_id=None)
    assert r2.new_status == TaskStatus.SENT
    assert r1.task is r2.task


async def test_event_log_written(db_session: AsyncSession) -> None:
    _, author, assignee, task = await _seed(db_session)
    svc = TaskStateService(db_session)
    await svc.record_created(task=task, actor_user_id=author.id)
    await svc.mark_sent(task_id=task.id, actor_user_id=None)
    await svc.accept(task_id=task.id, actor_user_id=assignee.id)

    events = await svc._events.list_for_task(task.id)
    types = [e.event_type for e in events]
    assert types == [
        TaskEventType.TASK_CREATED.value,
        TaskEventType.TASK_SENT.value,
        TaskEventType.TASK_ACCEPTED.value,
    ]
