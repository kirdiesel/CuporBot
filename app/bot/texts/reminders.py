"""Короткие тексты напоминаний."""
from __future__ import annotations

from html import escape

from app.bot.premium_emoji import EID, pe
from app.infrastructure.db.models import Task, User


def _mention(user: User | None) -> str:
    if user is None:
        return "исполнитель"
    if user.username:
        return f"@{escape(user.username)}"
    if user.full_name:
        return escape(user.full_name)
    return f"id{user.telegram_user_id}"


def touch_1(task: Task) -> str:
    return f"{pe(EID.BELL)} Напоминаю про задачу <b>#{task.id} · {escape(task.title)}</b>."


def touch_2(task: Task) -> str:
    return (
        f"{pe(EID.BELL)} Второе напоминание по задаче <b>#{task.id}</b>. "
        "Если не актуально — нажмите «Отклонить» на карточке."
    )


def touch_author(task: Task, assignee: User) -> str:
    return (
        f"{pe(EID.BELL)} Исполнитель {_mention(assignee)} пока не реагирует "
        f"на задачу <b>#{task.id} · {escape(task.title)}</b>."
    )


def acceptance_warn(task: Task, assignee: User) -> str:
    return (
        f"{pe(EID.GIFT)} Не забудьте проверить работу по задаче <b>#{task.id}</b> "
        f"от {_mention(assignee)}."
    )


def deadline_warn(task: Task) -> str:
    return f"{pe(EID.CLOCK)} Через 2 часа дедлайн по задаче <b>#{task.id} · {escape(task.title)}</b>."


def deadline_at(task: Task) -> str:
    return f"{pe(EID.CLOCK)} Дедлайн по задаче <b>#{task.id}</b> наступил."


def overdue(task: Task) -> str:
    return f"{pe(EID.TIME_PASSED)} Задача <b>#{task.id}</b> просрочена."


def overdue_author(task: Task, assignee: User) -> str:
    return (
        f"{pe(EID.TIME_PASSED)} Задача <b>#{task.id}</b> просрочена у "
        f"{_mention(assignee)}. Срочно?"
    )
