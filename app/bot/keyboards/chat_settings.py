"""Клавиатуры настроек чата."""
from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from app.bot.callback_data import HomeCallback, SettingsCallback
from app.bot.premium_emoji import EID
from app.infrastructure.db.models import Chat, ChatSettings


def build_chat_list(chats: list[Chat]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for chat in chats:
        title = (chat.title or "—")[:42]
        rows.append([
            InlineKeyboardButton(
                text=title,
                callback_data=SettingsCallback(tab="general", chat_id=chat.id).pack(),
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


def _tabs_row(chat_id: int, active: str) -> list[InlineKeyboardButton]:
    def tab(name: str, label: str, icon: str) -> InlineKeyboardButton:
        mark = " ✓" if active == name else ""
        return InlineKeyboardButton(
            text=label + mark,
            callback_data=SettingsCallback(tab=name, chat_id=chat_id).pack(),
            icon_custom_emoji_id=icon,
        )
    return [
        tab("general", "Общее", EID.SETTINGS),
        tab("report",  "Отчёт", EID.CHART_UP),
        tab("danger",  "Опасная", EID.LOCK),
    ]


def _nav_row() -> list[InlineKeyboardButton]:
    return [
        InlineKeyboardButton(
            text="К списку чатов",
            callback_data=HomeCallback(action="settings").pack(),
            icon_custom_emoji_id=EID.PEOPLE,
        ),
        InlineKeyboardButton(
            text="Меню",
            callback_data=HomeCallback(action="menu").pack(),
            icon_custom_emoji_id=EID.HOME,
        ),
    ]


def build_general_tab(chat_id: int, settings: ChatSettings) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [_tabs_row(chat_id, "general")]

    # Режим напоминаний (переключатели)
    def _mode(code: str, label: str, icon: str) -> InlineKeyboardButton:
        mark = " ✓" if settings.reminder_mode == code else ""
        return InlineKeyboardButton(
            text=label + mark,
            callback_data=SettingsCallback(tab="general", chat_id=chat_id, field="reminder_mode", value=code).pack(),
            icon_custom_emoji_id=icon,
        )
    rows.append([_mode("chat_only", "Чат", EID.MEGAPHONE),
                 _mode("dm_only", "ЛС", EID.BELL),
                 _mode("hybrid", "Гибрид", EID.PEOPLE)])

    # Ambiguity toggle
    amb_label = "Выкл. AI-уточнения" if settings.ambiguity_prompts_enabled else "Вкл. AI-уточнения"
    rows.append([
        InlineKeyboardButton(
            text=amb_label,
            callback_data=SettingsCallback(
                tab="general", chat_id=chat_id,
                field="ambiguity_prompts_enabled",
                value="off" if settings.ambiguity_prompts_enabled else "on",
            ).pack(),
            icon_custom_emoji_id=EID.EYE_HIDDEN if settings.ambiguity_prompts_enabled else EID.EYE,
        )
    ])

    # Touch preset
    def _preset(code: str, label: str) -> InlineKeyboardButton:
        mark = " ✓" if settings.touch_preset == code else ""
        return InlineKeyboardButton(
            text=label + mark,
            callback_data=SettingsCallback(tab="general", chat_id=chat_id, field="touch_preset", value=code).pack(),
            icon_custom_emoji_id=EID.CLOCK,
        )
    rows.append([_preset("fast", "Быстрые"),
                 _preset("default", "Стандарт"),
                 _preset("slow", "Медленные")])

    rows.append(_nav_row())
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_report_tab(chat_id: int, settings: ChatSettings) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [_tabs_row(chat_id, "report")]

    # On/Off
    label = "Выкл. еженедельный отчёт" if settings.weekly_report_enabled else "Вкл. еженедельный отчёт"
    rows.append([
        InlineKeyboardButton(
            text=label,
            callback_data=SettingsCallback(
                tab="report", chat_id=chat_id,
                field="weekly_report_enabled",
                value="off" if settings.weekly_report_enabled else "on",
            ).pack(),
            icon_custom_emoji_id=EID.EYE_HIDDEN if settings.weekly_report_enabled else EID.EYE,
        )
    ])

    # Выбор дня недели
    def _day(code: int, label: str) -> InlineKeyboardButton:
        mark = " ✓" if settings.weekly_report_day == code else ""
        return InlineKeyboardButton(
            text=label + mark,
            callback_data=SettingsCallback(tab="report", chat_id=chat_id, field="weekly_report_day", value=str(code)).pack(),
        )
    rows.append([_day(0, "Пн"), _day(1, "Вт"), _day(2, "Ср"), _day(3, "Чт"), _day(4, "Пт"), _day(5, "Сб"), _day(6, "Вс")])

    # Получить отчёт сейчас
    rows.append([
        InlineKeyboardButton(
            text="Получить отчёт сейчас",
            callback_data=SettingsCallback(tab="report", chat_id=chat_id, field="get_now").pack(),
            icon_custom_emoji_id=EID.CHART_UP,
        )
    ])

    rows.append(_nav_row())
    return InlineKeyboardMarkup(inline_keyboard=rows)


def build_danger_tab(chat_id: int, chat: Chat) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = [_tabs_row(chat_id, "danger")]

    action_label = "Отключить бота в этом чате" if chat.is_tracked else "Включить бота в этом чате"
    rows.append([
        InlineKeyboardButton(
            text=action_label,
            callback_data=SettingsCallback(
                tab="danger", chat_id=chat_id,
                field="is_tracked",
                value="off" if chat.is_tracked else "on",
            ).pack(),
            icon_custom_emoji_id=EID.EYE_HIDDEN if chat.is_tracked else EID.EYE,
        )
    ])
    rows.append(_nav_row())
    return InlineKeyboardMarkup(inline_keyboard=rows)
