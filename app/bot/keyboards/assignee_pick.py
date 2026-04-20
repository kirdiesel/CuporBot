"""Клавиатура picker'а исполнителя (UC-3B)."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.callback_data import AssigneeCallback
from app.bot.premium_emoji import EID
from app.infrastructure.db.models import User


def _label(user: User) -> str:
    if user.full_name:
        return user.full_name[:40]
    if user.username:
        return "@" + user.username
    return f"id{user.telegram_user_id}"


def build_assignee_picker(task_id: int, candidates: list[User], *, limit: int = 8) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for user in candidates[:limit]:
        rows.append([
            InlineKeyboardButton(
                text=_label(user),
                callback_data=AssigneeCallback(
                    action="pick",
                    task_id=task_id,
                    value=str(user.id),
                ).pack(),
                icon_custom_emoji_id=EID.PROFILE,
            )
        ])
    rows.append([
        InlineKeyboardButton(
            text="Ввести @username",
            callback_data=AssigneeCallback(action="manual", task_id=task_id).pack(),
            icon_custom_emoji_id=EID.WRITE,
        )
    ])
    rows.append([
        InlineKeyboardButton(
            text="Пусть возьмёт сам в чате",
            callback_data=AssigneeCallback(action="let_anyone", task_id=task_id).pack(),
            icon_custom_emoji_id=EID.PEOPLE,
        )
    ])
    rows.append([
        InlineKeyboardButton(
            text="Отменить поручение",
            callback_data=AssigneeCallback(action="cancel", task_id=task_id).pack(),
            icon_custom_emoji_id=EID.CROSS,
        )
    ])
    return InlineKeyboardMarkup(inline_keyboard=rows)
