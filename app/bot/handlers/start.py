"""`/start` в ЛС.

Два режима:
    - обычный `/start` → приветствие + главное inline-меню.
    - `/start take_N` (deep-link из chat-card) → открыть ЛС-карточку задачи
      назначенному исполнителю.
"""
from __future__ import annotations

from contextlib import suppress

import structlog
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.filters import CommandObject, CommandStart
from aiogram.types import Message, ReplyKeyboardRemove
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.tasks.state_service import DomainError, TaskStateService
from app.bot.keyboards.author_review import build_author_card_for_status
from app.bot.keyboards.main_menu import build_home_inline
from app.bot.keyboards.task_card import build_executor_card_sent
from app.bot.services.task_cards import upsert_card
from app.bot.texts.menu import render_welcome
from app.bot.texts.tasks import render_author_live_card, render_executor_card_sent
from app.infrastructure.db.models import User
from app.infrastructure.db.repositories import TaskRepository, UserRepository

log = structlog.get_logger(__name__)
router = Router(name="start")


@router.message(CommandStart(), F.chat.type == "private")
async def cmd_start(
    message: Message,
    command: CommandObject,
    bot: Bot,
    session: AsyncSession,
    actor: User,
) -> None:
    payload = (command.args or "").strip()

    if payload.startswith("take_"):
        try:
            task_id = int(payload[5:])
        except ValueError:
            task_id = -1
        if task_id > 0:
            await _handle_take_deeplink(
                message=message, bot=bot, session=session, actor=actor, task_id=task_id,
            )
            return

    await _send_welcome(message, bot)


async def _send_welcome(message: Message, bot: Bot) -> None:
    # Одноразово гасим старую reply-клавиатуру, если у пользователя она была
    # с ранних версий бота.
    with suppress(TelegramBadRequest, TelegramForbiddenError):
        placeholder = await bot.send_message(
            chat_id=message.chat.id,
            text="…",
            reply_markup=ReplyKeyboardRemove(),
        )
        await bot.delete_message(chat_id=message.chat.id, message_id=placeholder.message_id)

    await message.answer(
        render_welcome(),
        parse_mode="HTML",
        reply_markup=build_home_inline(),
    )


async def _handle_take_deeplink(
    *,
    message: Message,
    bot: Bot,
    session: AsyncSession,
    actor: User,
    task_id: int,
) -> None:
    tasks = TaskRepository(session)
    users = UserRepository(session)

    task = await tasks.get(task_id)
    if task is None:
        await message.answer("Задача не найдена.")
        await _send_welcome(message, bot)
        return

    svc = TaskStateService(session)

    # Открытый claim: исполнитель не определён → первый, кто пришёл по
    # deep-link'у, становится исполнителем. UC-3C «Пусть возьмёт сам в чате».
    if task.assignee_user_id is None:
        # Optimistic claim: сразу пишем в БД с условием WHERE assignee IS NULL.
        # Если двое кликнули одновременно, только один получит 1 affected row.
        from sqlalchemy import update as sa_update

        from app.infrastructure.db.models import Task as TaskModel
        res = await session.execute(
            sa_update(TaskModel)
            .where(TaskModel.id == task.id, TaskModel.assignee_user_id.is_(None))
            .values(assignee_user_id=actor.id)
        )
        if (res.rowcount or 0) == 0:
            # Кто-то успел раньше.
            await message.answer("Поручение уже забрал другой участник чата.")
            await _send_welcome(message, bot)
            return
        await session.refresh(task)
        with suppress(DomainError):
            await svc.mark_sent(task_id=task.id, actor_user_id=None)
        with suppress(DomainError):
            await svc.accept(task_id=task.id, actor_user_id=actor.id)
    elif task.assignee_user_id != actor.id:
        await message.answer("Эта задача не вам назначена.")
        await _send_welcome(message, bot)
        return
    else:
        # Назначенный исполнитель впервые открыл бота — просто двигаем NEW → SENT
        if task.status == "new":
            with suppress(DomainError):
                await svc.mark_sent(task_id=task.id, actor_user_id=None)

    author = await users.get(task.author_user_id) if task.author_user_id else None

    # Карточка исполнителю в ЛС — с Принять/Отклонить (если SENT) или
    # с «Отметить выполненной» (если он уже IN_PROGRESS после claim-а).
    if author is not None:
        if task.status == "in_progress":
            from app.bot.keyboards.task_card import build_executor_card_in_progress
            from app.bot.texts.tasks import render_executor_card_in_progress
            exec_text = render_executor_card_in_progress(task, author)
            exec_markup = build_executor_card_in_progress(task.id)
        else:
            exec_text = render_executor_card_sent(task, author)
            exec_markup = build_executor_card_sent(task.id)
        await upsert_card(
            bot=bot, task=task, user=actor, role="executor",
            text=exec_text, markup=exec_markup, notify=True,
        )

    # Живая карточка автора — обновить под актуальный статус.
    if author is not None:
        await upsert_card(
            bot=bot,
            task=task,
            user=author,
            role="author",
            text=render_author_live_card(task, actor),
            markup=build_author_card_for_status(task.status, task.id),
            notify=False,
        )

    # Chat-card — если была опубликована, перевести в фазу C (в работе, без кнопок).
    if task.group_card_message_id is not None and author is not None:
        from app.bot.services.group_card import upsert_group_card
        from app.bot.texts.group_card import render_group_phase_c
        from app.infrastructure.db.repositories import ChatRepository
        chat_obj = await ChatRepository(session).get(task.chat_id)
        if chat_obj is not None:
            await upsert_group_card(
                bot=bot, task=task, chat=chat_obj,
                text=render_group_phase_c(task, author, actor),
                markup=None,
            )

    # Короткое приветствие + главное меню, один раз.
    await message.answer(
        render_welcome() + f"\n\n<i>Вам назначена задача #{task.id}. Карточка выше.</i>",
        parse_mode="HTML",
        reply_markup=build_home_inline(),
    )
