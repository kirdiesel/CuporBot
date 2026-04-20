"""/status — короткая диагностика: сколько чатов подключено, сколько задач.

Пригодится в разработке. В проде — тоже не помешает, всегда хорошо видеть
состояние.
"""
from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.premium_emoji import EID, pe
from app.domain import OPEN_STATUSES
from app.infrastructure.db.models import Chat, Task


router = Router(name="diagnostics")


@router.message(Command("status"), F.chat.type == "private")
async def cmd_status(message: Message, session: AsyncSession) -> None:
    tracked_chats = await session.scalar(
        select(func.count()).select_from(Chat).where(Chat.is_tracked.is_(True))
    ) or 0
    open_tasks = await session.scalar(
        select(func.count()).select_from(Task).where(
            Task.status.in_([s.value for s in OPEN_STATUSES])
        )
    ) or 0

    text = (
        f"{pe(EID.CHART_BAR)} <b>Статус</b>\n\n"
        f"Подключённых чатов: <b>{tracked_chats}</b>\n"
        f"Активных задач: <b>{open_tasks}</b>"
    )
    await message.answer(text, parse_mode="HTML")
