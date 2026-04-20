"""Автор на приёмке задачи (UC-10: accept / rework).

Живые карточки:
    - Автор жмёт «Принять работу»: статус CLOSED → edit карточки автора
      (финальный текст, без кнопок). Исполнителю — edit его read-only карточки
      на «закрыто», без уведомления (он уже сдал и знает).
    - Автор жмёт «На доработку»: ForceReply → комментарий → статус REWORK.
      Исполнителю — карточка обновляется и **с уведомлением**: delete+send,
      появляется снова в ленте с комментарием автора и кнопкой «Готово».
"""
from __future__ import annotations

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
from app.bot.callback_data import ReviewCallback
from app.bot.fsm.groups import ReworkNoteFSM
from app.bot.keyboards.author_review import build_author_card_for_status
from app.bot.keyboards.task_card import build_executor_card_in_progress
from app.bot.services.group_card import upsert_group_card
from app.bot.services.task_cards import upsert_card
from app.bot.texts.group_card import (
    render_group_phase_c,
    render_group_phase_e,
    render_group_rework_note,
)
from app.bot.texts.tasks import (
    render_author_live_card,
    render_author_rework_prompt,
    render_executor_card_closed,
    render_executor_card_rework,
)
from app.infrastructure.db.models import User
from app.infrastructure.db.repositories import ChatRepository, TaskRepository, UserRepository


log = structlog.get_logger(__name__)
router = Router(name="author_review")
# Router-уровневый filter F.message.chat.type падает, если callback.message
# недоступен (старые сообщения) — проверяем chat-type внутри handler'ов.


@router.callback_query(ReviewCallback.filter(F.action == "accept"))
async def on_accept(
    callback: CallbackQuery,
    callback_data: ReviewCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    svc = TaskStateService(session)
    try:
        result = await svc.close(task_id=callback_data.task_id, actor_user_id=actor.id)
    except PermissionDeniedError:
        await callback.answer("Эту задачу может закрыть только автор.", show_alert=True)
        return
    except DomainError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    task = result.task
    users = UserRepository(session)
    assignee = await users.get(task.assignee_user_id) if task.assignee_user_id else None

    # AI-память: закрытая задача увеличивает вес исполнителя в этом чате для
    # данной темы. В будущих детекциях он окажется в топе кандидатов.
    if assignee is not None and task.topic_signature:
        from app.infrastructure.db.repositories.user_signals import UserSignalRepository
        await UserSignalRepository(session).bump(
            chat_id=task.chat_id, user_id=assignee.id,
            topic_signature=task.topic_signature, delta=1.0,
        )

    # Живая карточка автора — финальный статус, без кнопок.
    await upsert_card(
        bot=bot,
        task=task,
        user=actor,
        role="author",
        text=render_author_live_card(task, assignee),
        markup=build_author_card_for_status(task.status, task.id),
        notify=False,
    )

    # Исполнителю — тихое обновление его read-only карточки на «закрыто».
    if assignee is not None:
        await upsert_card(
            bot=bot,
            task=task,
            user=assignee,
            role="executor",
            text=render_executor_card_closed(task, actor),
            markup=None,
            notify=False,
        )

    # Финальный апдейт chat-карточки (если была).
    if task.group_card_message_id is not None and assignee is not None:
        chats = ChatRepository(session)
        chat = await chats.get(task.chat_id)
        if chat is not None:
            await upsert_group_card(
                bot=bot,
                task=task,
                chat=chat,
                text=render_group_phase_e(task, actor, assignee),
                markup=None,
            )

    await callback.answer("Принято")


@router.callback_query(ReviewCallback.filter(F.action == "rework"))
async def on_rework(
    callback: CallbackQuery,
    callback_data: ReviewCallback,
    session: AsyncSession,
    actor: User,
    state: FSMContext,
    bot: Bot,
) -> None:
    tasks = TaskRepository(session)
    task = await tasks.get(callback_data.task_id)
    if task is None or task.author_user_id != actor.id:
        await callback.answer("Эта задача не ваша.", show_alert=True)
        return

    await state.set_state(ReworkNoteFSM.waiting_for_comment)
    await state.update_data(task_id=task.id)
    # Шлём в личку автора, а не в callback.message.chat — так работает даже
    # если сообщение-карточка уже недоступно.
    try:
        await bot.send_message(
            chat_id=actor.telegram_user_id,
            text=render_author_rework_prompt(task),
            parse_mode="HTML",
            reply_markup=ForceReply(selective=False, input_field_placeholder="Что поправить?"),
        )
    except (TelegramBadRequest, TelegramForbiddenError) as exc:
        log.warning("author_review.prompt_failed", task_id=task.id, error=str(exc))
    await callback.answer()


@router.message(ReworkNoteFSM.waiting_for_comment, F.chat.type == "private", F.text)
async def on_rework_comment(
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

    comment = (message.text or "").strip()
    if not comment:
        await message.answer("Комментарий пустой. Попробуйте ещё раз через кнопку «На доработку».")
        return

    svc = TaskStateService(session)
    try:
        result = await svc.request_rework(
            task_id=task_id, actor_user_id=actor.id, comment=comment,
        )
    except PermissionDeniedError:
        await message.answer("Эту задачу может вернуть только автор.")
        return
    except DomainError as exc:
        await message.answer(str(exc))
        return

    task = result.task
    users = UserRepository(session)
    assignee = await users.get(task.assignee_user_id) if task.assignee_user_id else None

    # Сносим вспомогательное ForceReply-сообщение автора — чтобы не засорять.
    try:
        await message.delete()
    except (TelegramBadRequest, TelegramForbiddenError):
        pass

    # Живая карточка автора: тихий апдейт со статусом REWORK и текстом комментария.
    await upsert_card(
        bot=bot,
        task=task,
        user=actor,
        role="author",
        text=render_author_live_card(task, assignee, rework_comment=comment),
        markup=build_author_card_for_status(task.status, task.id),
        notify=False,
    )

    # Исполнителю — УВЕДОМЛЕНИЕ (delete+send): новая карточка с кнопкой Готово.
    if assignee is not None:
        await upsert_card(
            bot=bot,
            task=task,
            user=assignee,
            role="executor",
            text=render_executor_card_rework(task, actor, comment),
            markup=build_executor_card_in_progress(task.id),
            notify=True,
        )

    # Синхронизируем chat-карточку (если была): rework-notice, без кнопок.
    if task.group_card_message_id is not None and assignee is not None:
        chats = ChatRepository(session)
        chat = await chats.get(task.chat_id)
        if chat is not None:
            await upsert_group_card(
                bot=bot,
                task=task,
                chat=chat,
                text=render_group_rework_note(task, actor, assignee),
                markup=None,
            )
