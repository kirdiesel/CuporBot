"""Callbacks на карточке задачи у исполнителя в ЛС.

Каждое действие:
    1. Меняет статус через TaskStateService.
    2. Обновляет живую карточку исполнителя (обычно edit, иначе send-new).
    3. Синхронизирует живую карточку автора: тихий edit при accept/decline,
       delete+send при submit (чтобы пришло уведомление с кнопками приёмки).
"""
from __future__ import annotations

from contextlib import suppress

import structlog
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ForceReply, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.tasks.state_service import (
    DomainError,
    PermissionDeniedError,
    TaskStateService,
)
from app.bot.callback_data import TaskCallback
from app.bot.fsm.groups import DeclineReasonFSM
from app.bot.keyboards.author_review import build_author_card_for_status
from app.bot.keyboards.task_card import build_executor_card_in_progress
from app.bot.services.group_card import upsert_group_card
from app.bot.services.task_cards import upsert_card
from app.bot.texts.group_card import (
    render_group_phase_c,
    render_group_phase_d,
    render_group_phase_declined,
)
from app.bot.texts.tasks import (
    render_author_live_card,
    render_executor_card_declined,
    render_executor_card_in_progress,
    render_executor_submitted_readonly,
)
from app.infrastructure.db.models import User
from app.infrastructure.db.repositories import ChatRepository, TaskRepository, UserRepository


log = structlog.get_logger(__name__)
router = Router(name="task_card")
# Router-уровневый filter убран — проверка в handler'ах (callback.message может
# быть недоступен для старых сообщений).


@router.callback_query(TaskCallback.filter(F.action == "accept"))
async def on_accept(
    callback: CallbackQuery,
    callback_data: TaskCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    svc = TaskStateService(session)
    try:
        result = await svc.accept(task_id=callback_data.task_id, actor_user_id=actor.id)
    except PermissionDeniedError:
        await callback.answer("Это задача не для вас.", show_alert=True)
        return
    except DomainError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    task = result.task
    users = UserRepository(session)
    author = await users.get(task.author_user_id) if task.author_user_id else None

    # Живая карточка исполнителя — edit прямо по callback.message
    if callback.message is not None and author is not None:
        await upsert_card(
            bot=bot,
            task=task,
            user=actor,
            role="executor",
            text=render_executor_card_in_progress(task, author),
            markup=build_executor_card_in_progress(task.id),
            notify=False,
        )

    # Тихо обновляем живую карточку автору.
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

    # Если в чате есть живая карточка — синхронизируем её в фазу C (без кнопок).
    if task.group_card_message_id is not None and author is not None:
        chats = ChatRepository(session)
        chat = await chats.get(task.chat_id)
        if chat is not None:
            await upsert_group_card(
                bot=bot,
                task=task,
                chat=chat,
                text=render_group_phase_c(task, author, actor),
                markup=None,
            )

    await callback.answer("Принято")


@router.callback_query(TaskCallback.filter(F.action == "decline"))
async def on_decline(
    callback: CallbackQuery,
    callback_data: TaskCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
    state: FSMContext,
) -> None:
    tasks_repo = TaskRepository(session)
    task = await tasks_repo.get(callback_data.task_id)
    if task is None or task.assignee_user_id != actor.id:
        await callback.answer("Это задача не для вас.", show_alert=True)
        return

    await state.set_state(DeclineReasonFSM.waiting_for_reason)
    await state.update_data(task_id=task.id)
    try:
        await bot.send_message(
            chat_id=actor.telegram_user_id,
            text=f"Напишите причину отклонения задачи <b>#{task.id}</b>:",
            parse_mode="HTML",
            reply_markup=ForceReply(selective=False, input_field_placeholder="Причина"),
        )
    except (TelegramBadRequest, TelegramForbiddenError) as exc:
        log.warning("decline.prompt_failed", task_id=task.id, error=str(exc))
    await callback.answer()


@router.message(DeclineReasonFSM.waiting_for_reason, F.chat.type == "private", F.text)
async def on_decline_reason(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    data = await state.get_data()
    await state.clear()
    task_id = data.get("task_id")
    if task_id is None:
        return
    reason = (message.text or "").strip()
    svc = TaskStateService(session)
    try:
        result = await svc.decline(task_id=task_id, actor_user_id=actor.id, reason=reason or None)
    except PermissionDeniedError:
        await message.answer("Это задача не для вас.")
        return
    except DomainError as exc:
        await message.answer(str(exc))
        return

    task = result.task
    users = UserRepository(session)
    author = await users.get(task.author_user_id) if task.author_user_id else None

    with suppress(Exception):  # noqa
        await message.delete()

    await upsert_card(
        bot=bot, task=task, user=actor, role="executor",
        text=render_executor_card_declined(task), markup=None, notify=False,
    )

    if author is not None:
        await upsert_card(
            bot=bot, task=task, user=author, role="author",
            text=render_author_live_card(task, actor),
            markup=build_author_card_for_status(task.status, task.id),
            notify=True,
        )

    if task.group_card_message_id is not None and author is not None:
        chats = ChatRepository(session)
        chat = await chats.get(task.chat_id)
        if chat is not None:
            await upsert_group_card(
                bot=bot, task=task, chat=chat,
                text=render_group_phase_declined(task, author, actor), markup=None,
            )


@router.callback_query(TaskCallback.filter(F.action == "submit"))
async def on_submit(
    callback: CallbackQuery,
    callback_data: TaskCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    svc = TaskStateService(session)
    try:
        result = await svc.submit(task_id=callback_data.task_id, actor_user_id=actor.id)
    except PermissionDeniedError:
        await callback.answer("Это задача не для вас.", show_alert=True)
        return
    except DomainError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    task = result.task
    users = UserRepository(session)
    author = await users.get(task.author_user_id) if task.author_user_id else None

    # Карточка исполнителя — read-only «Сдано. Жду проверки».
    if author is not None:
        await upsert_card(
            bot=bot,
            task=task,
            user=actor,
            role="executor",
            text=render_executor_submitted_readonly(task, author),
            markup=None,
            notify=False,
        )

    # Автору — это событие с действием → notify=True (delete+send),
    # в живой карточке появятся кнопки приёмки.
    if author is not None:
        await upsert_card(
            bot=bot,
            task=task,
            user=author,
            role="author",
            text=render_author_live_card(task, actor),
            markup=build_author_card_for_status(task.status, task.id),
            notify=True,
        )

    if task.group_card_message_id is not None and author is not None:
        chats = ChatRepository(session)
        chat = await chats.get(task.chat_id)
        if chat is not None:
            await upsert_group_card(
                bot=bot,
                task=task,
                chat=chat,
                text=render_group_phase_d(task, author, actor),
                markup=None,
            )

    await callback.answer("Сдано")
