"""Настройки чата в ЛС (UC-15)."""
from __future__ import annotations

from contextlib import suppress

import structlog
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callback_data import HomeCallback, SettingsCallback
from app.bot.keyboards.chat_settings import (
    build_chat_list,
    build_danger_tab,
    build_general_tab,
    build_report_tab,
)
from app.bot.texts.settings import (
    render_chat_list,
    render_chat_settings_danger,
    render_chat_settings_general,
    render_chat_settings_report,
)
from app.infrastructure.db.models import User
from app.infrastructure.db.repositories import ChatRepository, ChatSettingsRepository


log = structlog.get_logger(__name__)
router = Router(name="chat_settings")


# ── Settings root: кликом из главного меню action=settings открывается «Чаты».
# Основная точка — обрабатывается в menu.py (render_settings_stub).
# Но из stub'а раскрываем список чатов через эту же SettingsCallback:
@router.callback_query(HomeCallback.filter(F.action == "chats"))
async def on_chats_from_home(
    callback: CallbackQuery,
    session: AsyncSession,
    actor: User,
) -> None:
    await _open_chat_list(callback, session)


@router.callback_query(SettingsCallback.filter())
async def on_settings(
    callback: CallbackQuery,
    callback_data: SettingsCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    if callback.message is None:
        await callback.answer()
        return

    chats_repo = ChatRepository(session)
    settings_repo = ChatSettingsRepository(session)

    chat = await chats_repo.get(callback_data.chat_id)
    if chat is None:
        await callback.answer("Чат не найден.", show_alert=True)
        return
    settings = await settings_repo.get_or_create(chat.id)

    # Обработать изменение поля
    field = callback_data.field
    value = callback_data.value
    changed = False
    if field == "reminder_mode" and value in {"chat_only", "dm_only", "hybrid"}:
        settings.reminder_mode = value
        changed = True
    elif field == "ambiguity_prompts_enabled":
        settings.ambiguity_prompts_enabled = value == "on"
        changed = True
    elif field == "touch_preset" and value in {"fast", "default", "slow"}:
        settings.touch_preset = value
        changed = True
    elif field == "weekly_report_enabled":
        settings.weekly_report_enabled = value == "on"
        changed = True
    elif field == "weekly_report_day":
        try:
            settings.weekly_report_day = int(value)
            changed = True
        except ValueError:
            pass
    elif field == "is_tracked":
        chat.is_tracked = value == "on"
        changed = True
    elif field == "get_now":
        from app.application.reports.weekly import build_weekly_report
        report = await build_weekly_report(session, chat=chat, period_days=7)
        await bot.send_message(
            chat_id=actor.telegram_user_id,
            text=report.text_html,
            parse_mode="HTML",
        )
        await callback.answer("Отчёт отправлен в ЛС.")
        return

    # Перерисовать под выбранную вкладку
    if callback_data.tab == "general":
        text = render_chat_settings_general(chat, settings)
        markup = build_general_tab(chat.id, settings)
    elif callback_data.tab == "report":
        text = render_chat_settings_report(chat, settings)
        markup = build_report_tab(chat.id, settings)
    elif callback_data.tab == "danger":
        text = render_chat_settings_danger(chat)
        markup = build_danger_tab(chat.id, chat)
    else:
        text = render_chat_settings_general(chat, settings)
        markup = build_general_tab(chat.id, settings)

    with suppress(TelegramBadRequest):
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=markup)
    await callback.answer("Сохранено" if changed else None)


async def _open_chat_list(callback: CallbackQuery, session: AsyncSession) -> None:
    chats_repo = ChatRepository(session)
    chats = await chats_repo.list_tracked()
    text = render_chat_list(chats)
    markup = build_chat_list(chats)
    if callback.message is not None:
        with suppress(TelegramBadRequest):
            await callback.message.edit_text(text, parse_mode="HTML", reply_markup=markup)
    await callback.answer()
