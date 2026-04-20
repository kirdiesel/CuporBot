"""Callbacks chat-карточки.

SPEC §4.2 + ITER 4d:
    - Принятие делается через deep-link (см. start.py, обработка /start take_N).
    - В чате после принятия кнопок нет — исполнитель работает через ЛС.
Этот модуль остаётся на случай legacy-кнопок (task-карточек в чате со
старыми callback'ами). Если кто-то нажмёт — вежливо объясним, что
продолжение — в ЛС.
"""
from __future__ import annotations

import structlog
from aiogram import F, Router
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callback_data import GroupClaimCallback


log = structlog.get_logger(__name__)
router = Router(name="group_card")


@router.callback_query(GroupClaimCallback.filter())
async def on_legacy_claim(
    callback: CallbackQuery,
    callback_data: GroupClaimCallback,
    session: AsyncSession,
) -> None:
    # Легаси-клик по старой кнопке (если она осталась в каком-то чате с прошлых
    # запусков). Просим открыть бота в ЛС.
    await callback.answer(
        "Продолжение — в личных сообщениях с ботом. Откройте чат с ботом.",
        show_alert=True,
    )
