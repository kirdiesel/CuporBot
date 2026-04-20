"""Клавиатура выбора срока (пресеты + ввод вручную + снять)."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.callback_data import DeadlinePresetCallback, HomeCallback
from app.bot.premium_emoji import EID


def build_deadline_picker(task_id: int) -> InlineKeyboardMarkup:
    def _btn(label: str, preset: str) -> InlineKeyboardButton:
        return InlineKeyboardButton(
            text=label,
            callback_data=DeadlinePresetCallback(task_id=task_id, preset=preset).pack(),
            icon_custom_emoji_id=EID.CALENDAR,
        )
    rows: list[list[InlineKeyboardButton]] = [
        [_btn("Сегодня 18:00", "today_18"), _btn("Завтра 18:00", "tomorrow_18")],
        [_btn("Через 3 дня",   "plus3d"),   _btn("Через неделю",  "plus7d")],
        [_btn("Через 2 недели", "plus14d")],
        [
            InlineKeyboardButton(
                text="Ввести дату вручную",
                callback_data=DeadlinePresetCallback(task_id=task_id, preset="manual").pack(),
                icon_custom_emoji_id=EID.WRITE,
            )
        ],
        [
            InlineKeyboardButton(
                text="Снять срок",
                callback_data=DeadlinePresetCallback(task_id=task_id, preset="clear").pack(),
                icon_custom_emoji_id=EID.CROSS,
            )
        ],
        [
            InlineKeyboardButton(
                text="Отмена",
                callback_data=HomeCallback(action="menu").pack(),
                icon_custom_emoji_id=EID.ARROW_DOWN,
            )
        ],
    ]
    return InlineKeyboardMarkup(inline_keyboard=rows)
