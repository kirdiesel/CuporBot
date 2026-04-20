"""Живые карточки задач в ЛС.

Правила:
    - одна карточка на пару (task_id, role). role ∈ {"author", "executor"}.
    - `notify=False` — тихий апдейт (edit_message_text). Если message_id
      сохранён, пробуем править его. При любой ошибке — шлём новое сообщение.
    - `notify=True` — перед отправкой нового удаляем старое, чтобы Telegram
      поднял уведомление (т. е. пользователь увидит новое появление).

Хранение message_id — прямо в `tasks.author_dm_message_id` /
`tasks.executor_dm_message_id`. Делается в той же транзакции, что и смена
статуса.
"""
from __future__ import annotations

from contextlib import suppress
from typing import Literal

import structlog
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import InlineKeyboardMarkup

from app.infrastructure.db.models import Task, User


log = structlog.get_logger(__name__)
Role = Literal["author", "executor"]


def _card_id(task: Task, role: Role) -> int | None:
    if role == "author":
        return task.author_dm_message_id
    return task.executor_dm_message_id


def _set_card_id(task: Task, role: Role, message_id: int | None) -> None:
    if role == "author":
        task.author_dm_message_id = message_id
    else:
        task.executor_dm_message_id = message_id


async def upsert_card(
    *,
    bot: Bot,
    task: Task,
    user: User,
    role: Role,
    text: str,
    markup: InlineKeyboardMarkup | None,
    notify: bool = False,
) -> int | None:
    """Обновить «живую» карточку. Возвращает актуальный message_id или None.

    - notify=False → пытаемся edit_message_text; если message_id нет — шлём новое.
    - notify=True  → удаляем старое (если есть), шлём новое, обновляем message_id.
    """
    stored = _card_id(task, role)

    if notify:
        # Принудительно обновляем — с уведомлением.
        if stored is not None:
            with suppress(TelegramBadRequest, TelegramForbiddenError):
                await bot.delete_message(chat_id=user.telegram_user_id, message_id=stored)
        return await _send_new(bot, task, user, role, text, markup)

    # notify=False → сначала пробуем тихий edit
    if stored is not None:
        try:
            await bot.edit_message_text(
                chat_id=user.telegram_user_id,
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
            log.info(
                "task_card.edit_failed_fallback_send",
                role=role, task_id=task.id, error=str(exc),
            )
        except TelegramForbiddenError:
            _set_card_id(task, role, None)
            return None

    return await _send_new(bot, task, user, role, text, markup)


async def _send_new(
    bot: Bot,
    task: Task,
    user: User,
    role: Role,
    text: str,
    markup: InlineKeyboardMarkup | None,
) -> int | None:
    try:
        message = await bot.send_message(
            chat_id=user.telegram_user_id,
            text=text,
            parse_mode="HTML",
            reply_markup=markup,
        )
    except TelegramForbiddenError:
        _set_card_id(task, role, None)
        return None
    except TelegramBadRequest as exc:
        log.warning("task_card.send_failed", role=role, task_id=task.id, error=str(exc))
        return None
    _set_card_id(task, role, message.message_id)
    return message.message_id


async def drop_card(*, bot: Bot, task: Task, user: User, role: Role) -> None:
    """Удалить сохранённую карточку и очистить message_id."""
    stored = _card_id(task, role)
    if stored is not None:
        with suppress(TelegramBadRequest, TelegramForbiddenError):
            await bot.delete_message(chat_id=user.telegram_user_id, message_id=stored)
    _set_card_id(task, role, None)
