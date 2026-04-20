"""Клавиатура ambiguity prompt автору (UC-2.5)."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.callback_data import AmbiguityCallback
from app.bot.premium_emoji import EID


def build_ambiguity_prompt(message_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Да, создать задачу",
                callback_data=AmbiguityCallback(action="create", message_id=message_id).pack(),
                icon_custom_emoji_id=EID.CHECK,
            )
        ],
        [
            InlineKeyboardButton(
                text="Нет, не задача",
                callback_data=AmbiguityCallback(action="skip", message_id=message_id).pack(),
                icon_custom_emoji_id=EID.CROSS,
            )
        ],
    ])
