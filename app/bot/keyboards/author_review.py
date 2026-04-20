"""Клавиатуры для живой карточки автора.

Правила:
    - в статусах, где исполнитель ещё может что-то сделать (sent, in_progress,
      rework) — доступны «Сменить исполнителя», «Срок», «Отменить»;
    - в awaiting_acceptance — «Принять работу / На доработку» + «Сменить срок»
      (пригождается если автор решил дать больше времени на rework);
    - в терминалах (closed/canceled/declined) — без кнопок.
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.callback_data import AuthorTaskCallback, ReviewCallback
from app.bot.premium_emoji import EID


def _edit_row(task_id: int) -> list[InlineKeyboardButton]:
    return [
        InlineKeyboardButton(
            text="Сменить исполнителя",
            callback_data=AuthorTaskCallback(action="reassign", task_id=task_id).pack(),
            icon_custom_emoji_id=EID.PEOPLE,
        ),
        InlineKeyboardButton(
            text="Срок",
            callback_data=AuthorTaskCallback(action="deadline", task_id=task_id).pack(),
            icon_custom_emoji_id=EID.CALENDAR,
        ),
    ]


def _cancel_row(task_id: int) -> list[InlineKeyboardButton]:
    return [
        InlineKeyboardButton(
            text="Отменить задачу",
            callback_data=AuthorTaskCallback(action="cancel", task_id=task_id).pack(),
            icon_custom_emoji_id=EID.TRASH,
        )
    ]


def build_author_review_card(task_id: int) -> InlineKeyboardMarkup:
    """awaiting_acceptance: приёмка + возможность подвинуть срок."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Принять работу",
                    callback_data=ReviewCallback(action="accept", task_id=task_id).pack(),
                    icon_custom_emoji_id=EID.CHECK,
                ),
            ],
            [
                InlineKeyboardButton(
                    text="На доработку",
                    callback_data=ReviewCallback(action="rework", task_id=task_id).pack(),
                    icon_custom_emoji_id=EID.PENCIL,
                ),
            ],
            [
                InlineKeyboardButton(
                    text="Сменить срок",
                    callback_data=AuthorTaskCallback(action="deadline", task_id=task_id).pack(),
                    icon_custom_emoji_id=EID.CALENDAR,
                ),
            ],
        ]
    )


def build_author_open_card(task_id: int) -> InlineKeyboardMarkup:
    """Задача в работе у исполнителя — что может автор."""
    return InlineKeyboardMarkup(inline_keyboard=[
        _edit_row(task_id),
        _cancel_row(task_id),
    ])


def build_author_card_for_status(task_status: str, task_id: int) -> InlineKeyboardMarkup | None:
    if task_status == "awaiting_acceptance":
        return build_author_review_card(task_id)
    if task_status in {"new", "sent", "in_progress", "rework"}:
        return build_author_open_card(task_id)
    return None
