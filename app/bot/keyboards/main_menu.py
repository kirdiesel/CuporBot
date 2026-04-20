"""Inline-меню в ЛС.

Одно «живое» сообщение-меню, которое редактируется при переходах между
разделами. Reply-клавиатура не используется, чтобы диалог не рос
бесконечно. Отдельные сообщения бот присылает только для карточек задач.
"""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.callback_data import HomeCallback
from app.bot.premium_emoji import EID


def build_home_inline() -> InlineKeyboardMarkup:
    """Главное меню — три раздела.

    «Мои задачи» показывает все активные задачи, где пользователь участвует
    (как автор ИЛИ как исполнитель). Отдельного раздела «Мои поручения» нет.
    """
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text="Мои задачи",
                callback_data=HomeCallback(action="tasks").pack(),
                icon_custom_emoji_id=EID.APPS,
            )],
            [InlineKeyboardButton(
                text="Настройки",
                callback_data=HomeCallback(action="settings").pack(),
                icon_custom_emoji_id=EID.SETTINGS,
            )],
            [InlineKeyboardButton(
                text="Помощь",
                callback_data=HomeCallback(action="help").pack(),
                icon_custom_emoji_id=EID.INFO,
            )],
        ]
    )


def build_back_to_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(
                text="Меню",
                callback_data=HomeCallback(action="menu").pack(),
                icon_custom_emoji_id=EID.ARROW_DOWN,
            )],
        ]
    )
