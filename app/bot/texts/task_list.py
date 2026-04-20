"""Тексты списков и read-only карточки задачи в меню."""
from __future__ import annotations

from datetime import datetime
from html import escape

from app.bot.premium_emoji import EID, pe
from app.domain import TASK_STATUS_LABELS, TaskStatus
from app.infrastructure.db.models import Task, User


def _mention(user: User | None) -> str:
    if user is None:
        return "—"
    if user.username:
        return f"@{escape(user.username)}"
    if user.full_name:
        return escape(user.full_name)
    return f"id{user.telegram_user_id}"


def _deadline(dt: datetime | None) -> str | None:
    return dt.strftime("%d.%m в %H:%M") if dt else None


def _status_label(status: str) -> str:
    try:
        enum = TaskStatus(status)
        return TASK_STATUS_LABELS[enum]
    except Exception:
        return status


def render_tasks_list(tasks: list[Task]) -> str:
    """Единый раздел. Показываем все активные задачи пользователя — и где
    он автор, и где исполнитель."""
    if not tasks:
        return (
            f"{pe(EID.APPS)} <b>Мои задачи</b>\n\n"
            "Пока пусто. Когда вас назначат исполнителем или вы сами поставите "
            "поручение в рабочем чате — задача появится здесь."
        )
    return (
        f"{pe(EID.APPS)} <b>Мои задачи</b>\n"
        f"Всего активных: <b>{len(tasks)}</b>\n"
        f"<i>роль указана в каждой строке: «я-исп.» или «я-автор»</i>"
    )


def render_task_readonly_view(
    task: Task,
    author: User | None,
    assignee: User | None,
    viewer_is_author: bool,
) -> str:
    """Короткая карточка задачи в меню. Без кнопок действий — управление
    через живую карточку в ЛС или в чате."""
    title = escape(task.title)
    lines = [f"{pe(EID.PAPERCLIP)} <b>#{task.id} · {title}</b>"]
    lines.append(f"{pe(EID.TAG)} Статус: <b>{_status_label(task.status)}</b>")
    lines.append(f"{pe(EID.PROFILE)} От: {_mention(author)} · Исполнитель: {_mention(assignee)}")
    lines.append(
        f"<i>Вы — {'автор' if viewer_is_author else 'исполнитель'}.</i>"
    )

    dl = _deadline(task.deadline_at)
    if dl:
        lines.append(f"{pe(EID.CALENDAR)} Срок: <b>{dl}</b>")

    if task.priority and task.priority != "none":
        label = {"high": "высокий", "medium": "средний", "low": "низкий"}[task.priority]
        lines.append(f"{pe(EID.TAG)} Приоритет: {label}")

    if task.description:
        lines.append("")
        lines.append(f"<blockquote expandable>{escape(task.description)}</blockquote>")

    return "\n".join(lines)
