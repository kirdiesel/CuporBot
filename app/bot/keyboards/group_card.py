"""Клавиатуры chat-карточки.

Фазы A (открытый claim) и B (ждём принятия конкретным исполнителем) используют
одну и ту же URL-кнопку-deep-link: `/start take_N`. Handler в `start.py`
различает случаи по `task.assignee_user_id` — если None, то первый, кто
кликнул, становится исполнителем.

Фаза C и дальше — без кнопок, работа через ЛС.
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


def _deep_link_button(task_id: int, bot_username: str, label: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text=label,
        url=f"https://t.me/{bot_username}?start=take_{task_id}",
    )


def build_group_phase_a(task_id: int, bot_username: str) -> InlineKeyboardMarkup:
    """Фаза A — «Взять в работу», открыто для всех."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[_deep_link_button(task_id, bot_username, "Взять в работу")]]
    )


def build_group_phase_b(task_id: int, bot_username: str) -> InlineKeyboardMarkup:
    """Фаза B — «Принять в работу», для конкретного назначенного."""
    return InlineKeyboardMarkup(
        inline_keyboard=[[_deep_link_button(task_id, bot_username, "Принять в работу")]]
    )
