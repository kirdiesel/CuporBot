"""Клавиатуры списка задач в меню (единый раздел «Мои задачи»)."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.callback_data import HomeCallback, TaskCallback
from app.bot.premium_emoji import EID
from app.infrastructure.db.models import Task


_STATUS_PREFIX: dict[str, str] = {
    "new":                   "🔔",
    "sent":                  "↗",
    "in_progress":           "▶",
    "rework":                "✎",
    "awaiting_acceptance":   "◆",
    "closed":                "✓",
    "declined":              "✗",
    "canceled":              "✗",
}


def _label(task: Task, *, my_user_id: int) -> str:
    """Кнопка-строка задачи. Роль обозначаем коротко: «я-исп.» / «я-автор»."""
    prefix = _STATUS_PREFIX.get(task.status, "•")
    role = "я-исп." if task.assignee_user_id == my_user_id else "я-автор"
    title = task.title.strip()
    if len(title) > 34:
        title = title[:33] + "…"
    return f"{prefix} #{task.id} · {title} · {role}"


def build_task_list(tasks: list[Task], *, my_user_id: int) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for task in tasks:
        rows.append([
            InlineKeyboardButton(
                text=_label(task, my_user_id=my_user_id),
                callback_data=TaskCallback(action="open", task_id=task.id).pack(),
                icon_custom_emoji_id=EID.PAPERCLIP,
            )
        ])
    rows.append([
        InlineKeyboardButton(
            text="Меню",
            callback_data=HomeCallback(action="menu").pack(),
            icon_custom_emoji_id=EID.ARROW_DOWN,
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_task_view_navigation() -> InlineKeyboardMarkup:
    """Клавиатура read-only карточки задачи в меню."""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="К списку",
                callback_data=HomeCallback(action="tasks").pack(),
                icon_custom_emoji_id=EID.ARROW_DOWN,
            ),
            InlineKeyboardButton(
                text="Меню",
                callback_data=HomeCallback(action="menu").pack(),
                icon_custom_emoji_id=EID.HOME,
            ),
        ],
    ])
