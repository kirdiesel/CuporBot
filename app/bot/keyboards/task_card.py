"""Клавиатуры карточек задач."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.callback_data import TaskCallback
from app.bot.premium_emoji import EID


def _aux_row(task_id: int) -> list[InlineKeyboardButton]:
    """Уточнить / Делегировать — доступно в SENT, IN_PROGRESS, REWORK."""
    return [
        InlineKeyboardButton(
            text="Уточнить",
            callback_data=TaskCallback(action="clarify", task_id=task_id).pack(),
            icon_custom_emoji_id=EID.WRITE,
        ),
        InlineKeyboardButton(
            text="Делегировать",
            callback_data=TaskCallback(action="delegate", task_id=task_id).pack(),
            icon_custom_emoji_id=EID.PEOPLE,
        ),
    ]


def build_executor_card_sent(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Принять",
                    callback_data=TaskCallback(action="accept", task_id=task_id).pack(),
                    icon_custom_emoji_id=EID.CHECK,
                ),
                InlineKeyboardButton(
                    text="Отклонить",
                    callback_data=TaskCallback(action="decline", task_id=task_id).pack(),
                    icon_custom_emoji_id=EID.CROSS,
                ),
            ],
            _aux_row(task_id),
        ]
    )


def build_executor_card_in_progress(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Отметить выполненной",
                    callback_data=TaskCallback(action="submit", task_id=task_id).pack(),
                    icon_custom_emoji_id=EID.CHECK,
                ),
            ],
            _aux_row(task_id),
        ]
    )
