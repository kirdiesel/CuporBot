"""Живая карточка задачи в групповом чате.

Один message_id на задачу: tasks.group_card_message_id.
edit-in-place при смене фаз; delete+send не делаем — в чате лишний шум.
"""
from __future__ import annotations

from contextlib import suppress

import structlog
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardMarkup

from app.infrastructure.db.models import Chat, Task


log = structlog.get_logger(__name__)


async def upsert_group_card(
    *,
    bot: Bot,
    task: Task,
    chat: Chat,
    text: str,
    markup: InlineKeyboardMarkup | None,
) -> int | None:
    """Обновить/создать chat-card для задачи. Возвращает актуальный message_id."""
    stored = task.group_card_message_id

    if stored is not None:
        try:
            await bot.edit_message_text(
                chat_id=chat.telegram_chat_id,
                message_id=stored,
                text=text,
                parse_mode="HTML",
                reply_markup=markup,
            )
            return stored
        except TelegramBadRequest as exc:
            msg = str(exc).lower()
            if "message is not modified" in msg:
                return stored
            log.info("group_card.edit_failed", task_id=task.id, error=str(exc))
        except TelegramForbiddenError:
            task.group_card_message_id = None
            return None

    try:
        message = await bot.send_message(
            chat_id=chat.telegram_chat_id,
            text=text,
            parse_mode="HTML",
            reply_markup=markup,
        )
    except (TelegramForbiddenError, TelegramBadRequest) as exc:
        log.warning("group_card.send_failed", task_id=task.id, error=str(exc))
        return None
    task.group_card_message_id = message.message_id
    return message.message_id


async def drop_group_card(*, bot: Bot, task: Task, chat: Chat) -> None:
    if task.group_card_message_id is None:
        return
    with suppress(TelegramBadRequest, TelegramForbiddenError):
        await bot.delete_message(
            chat_id=chat.telegram_chat_id,
            message_id=task.group_card_message_id,
        )
    task.group_card_message_id = None
