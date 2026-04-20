"""UC-8 Clarification relay: исполнитель задаёт вопрос автору через бота."""
from __future__ import annotations

from contextlib import suppress
from datetime import datetime, timedelta
from html import escape

import structlog
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    CallbackQuery,
    ForceReply,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callback_data import TaskCallback
from app.bot.fsm.groups import ClarificationFSM
from app.bot.premium_emoji import EID, pe
from app.domain import TaskEventType
from app.infrastructure.db.models import ClarificationSession, Task, User
from app.infrastructure.db.repositories import TaskEventRepository, TaskRepository, UserRepository


log = structlog.get_logger(__name__)
router = Router(name="clarification")


def _build_reply_button(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="Ответить",
            callback_data=TaskCallback(action="clarify_reply", task_id=task_id).pack(),
            icon_custom_emoji_id=EID.WRITE,
        )
    ]])


@router.callback_query(TaskCallback.filter(F.action == "clarify"))
async def on_start_clarify(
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
        await callback.answer("Эта задача не для вас.", show_alert=True)
        return

    await state.set_state(ClarificationFSM.waiting_for_question)
    await state.update_data(task_id=task.id)
    with suppress(TelegramBadRequest, TelegramForbiddenError):
        await bot.send_message(
            chat_id=actor.telegram_user_id,
            text=f"{pe(EID.WRITE)} Вопрос автору по задаче <b>#{task.id}</b>?",
            parse_mode="HTML",
            reply_markup=ForceReply(selective=False, input_field_placeholder="Ваш вопрос"),
        )
    await callback.answer()


@router.message(ClarificationFSM.waiting_for_question, F.chat.type == "private", F.text)
async def on_question_text(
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
    question = (message.text or "").strip()
    if not question:
        await message.answer("Вопрос пустой.")
        return

    tasks_repo = TaskRepository(session)
    users_repo = UserRepository(session)
    events = TaskEventRepository(session)
    task = await tasks_repo.get(task_id)
    if task is None:
        return
    author = await users_repo.get(task.author_user_id) if task.author_user_id else None

    # Сохраняем событие и пересылаем автору
    await events.append(
        task_id=task.id,
        event_type=TaskEventType.CLARIFICATION_QUESTION,
        actor_user_id=actor.id,
        payload={"text": question},
    )
    # Создаём открытую clarification_session, если нет
    session.add(ClarificationSession(
        task_id=task.id,
        executor_user_id=actor.id,
        author_user_id=task.author_user_id or actor.id,
        status="open",
        expires_at=datetime.now() + timedelta(hours=48),
    ))

    with suppress(Exception):  # noqa: BLE001
        await message.delete()

    await message.answer(
        f"{pe(EID.CHECK)} Вопрос отправлен автору. Я передам ответ, как только получу его.",
        parse_mode="HTML",
    )
    if author is not None:
        with suppress(TelegramBadRequest, TelegramForbiddenError):
            await bot.send_message(
                chat_id=author.telegram_user_id,
                text=(
                    f"{pe(EID.WRITE)} <b>@{escape(actor.username or actor.full_name or 'исполнитель')}"
                    f"</b> спрашивает по задаче <b>#{task.id}</b>:\n"
                    f"<blockquote>{escape(question)}</blockquote>"
                ),
                parse_mode="HTML",
                reply_markup=_build_reply_button(task.id),
            )


@router.callback_query(TaskCallback.filter(F.action == "clarify_reply"))
async def on_start_reply(
    callback: CallbackQuery,
    callback_data: TaskCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
    state: FSMContext,
) -> None:
    tasks_repo = TaskRepository(session)
    task = await tasks_repo.get(callback_data.task_id)
    if task is None or task.author_user_id != actor.id:
        await callback.answer("Это не ваша задача.", show_alert=True)
        return
    await state.set_state(ClarificationFSM.waiting_for_answer)
    await state.update_data(task_id=task.id)
    with suppress(TelegramBadRequest, TelegramForbiddenError):
        await bot.send_message(
            chat_id=actor.telegram_user_id,
            text=f"{pe(EID.WRITE)} Ответ по задаче <b>#{task.id}</b>:",
            parse_mode="HTML",
            reply_markup=ForceReply(selective=False, input_field_placeholder="Ваш ответ"),
        )
    await callback.answer()


@router.message(ClarificationFSM.waiting_for_answer, F.chat.type == "private", F.text)
async def on_answer_text(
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
    answer = (message.text or "").strip()
    if not answer:
        await message.answer("Пустой ответ.")
        return

    tasks_repo = TaskRepository(session)
    users_repo = UserRepository(session)
    events = TaskEventRepository(session)
    task = await tasks_repo.get(task_id)
    if task is None:
        return
    assignee = await users_repo.get(task.assignee_user_id) if task.assignee_user_id else None

    await events.append(
        task_id=task.id,
        event_type=TaskEventType.CLARIFICATION_ANSWER,
        actor_user_id=actor.id,
        payload={"text": answer},
    )

    with suppress(Exception):  # noqa: BLE001
        await message.delete()

    await message.answer(f"{pe(EID.CHECK)} Ответ передан.", parse_mode="HTML")
    if assignee is not None:
        with suppress(TelegramBadRequest, TelegramForbiddenError):
            await bot.send_message(
                chat_id=assignee.telegram_user_id,
                text=(
                    f"{pe(EID.WRITE)} <b>Ответ автора по задаче "
                    f"#{task.id}:</b>\n<blockquote>{escape(answer)}</blockquote>"
                ),
                parse_mode="HTML",
            )
