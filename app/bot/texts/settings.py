"""Тексты вкладок настроек чата."""
from __future__ import annotations

from html import escape

from app.bot.premium_emoji import EID, pe
from app.infrastructure.db.models import Chat, ChatSettings


_REMINDER_MODE_LABEL = {
    "chat_only": "только в чат",
    "dm_only": "только в ЛС",
    "hybrid": "гибрид (ЛС, при необходимости — тег в чат)",
}

_PRESET_LABEL = {
    "fast": "быстрые (15 мин / 1 ч / 4 ч)",
    "default": "стандарт (30 мин / 2 ч / 24 ч)",
    "slow": "медленные (1 ч / 4 ч / 24 ч)",
    "custom": "свои",
}


def render_chat_list(chats: list[Chat]) -> str:
    if not chats:
        return (
            f"{pe(EID.PEOPLE)} <b>Мои чаты</b>\n\n"
            "Пока не подключено ни одного чата. Добавьте меня в рабочий чат, "
            "я появлюсь в этом списке."
        )
    return f"{pe(EID.PEOPLE)} <b>Мои чаты</b>\nПодключено: <b>{len(chats)}</b>"


def render_chat_settings_general(chat: Chat, settings: ChatSettings) -> str:
    title = escape(chat.title or "—")
    mode = _REMINDER_MODE_LABEL.get(settings.reminder_mode, settings.reminder_mode)
    preset = _PRESET_LABEL.get(settings.touch_preset, settings.touch_preset)
    ambiguity = "включены" if settings.ambiguity_prompts_enabled else "отключены"
    return (
        f"{pe(EID.SETTINGS)} <b>{title}</b>\n"
        f"<i>Настройки → {title} → Общее</i>\n\n"
        f"{pe(EID.BELL)} Режим напоминаний: <b>{mode}</b>\n"
        f"{pe(EID.INFO)} AI-уточнения: <b>{ambiguity}</b>\n"
        f"{pe(EID.CLOCK)} Тайминги: <b>{preset}</b>"
    )


def render_chat_settings_report(chat: Chat, settings: ChatSettings) -> str:
    title = escape(chat.title or "—")
    enabled = "включён" if settings.weekly_report_enabled else "выключен"
    day = settings.weekly_report_day
    time = settings.weekly_report_time or "10:00"
    day_label = {0: "Пн", 1: "Вт", 2: "Ср", 3: "Чт", 4: "Пт", 5: "Сб", 6: "Вс"}.get(day if day is not None else -1, "—")
    return (
        f"{pe(EID.CHART_UP)} <b>{title}</b>\n"
        f"<i>Настройки → {title} → Отчёт</i>\n\n"
        f"{pe(EID.CHART_UP)} Еженедельный отчёт: <b>{enabled}</b>\n"
        f"{pe(EID.CALENDAR)} День: <b>{day_label}</b>\n"
        f"{pe(EID.CLOCK)} Время: <b>{time}</b>"
    )


def render_chat_settings_danger(chat: Chat) -> str:
    title = escape(chat.title or "—")
    tracked = "подключён" if chat.is_tracked else "отключён"
    return (
        f"{pe(EID.LOCK)} <b>{title}</b>\n"
        f"<i>Настройки → {title} → Опасная зона</i>\n\n"
        f"Бот в этом чате: <b>{tracked}</b>"
    )
