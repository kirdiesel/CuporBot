"""Действия автора над своей задачей (UC-11).

- reassign → picker исполнителя, дальше reuse assignee_pick
- deadline → пресеты, на «manual» — FSM с ForceReply
- cancel   → подтверждение → cancel
"""
from __future__ import annotations

from contextlib import suppress
from datetime import datetime, timedelta

import dateparser
import structlog
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ForceReply, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.tasks.state_service import DomainError, TaskStateService
from app.bot.callback_data import (
    AuthorTaskCallback,
    DeadlinePresetCallback,
    HomeCallback,
)
from app.bot.fsm.groups import DeadlineInputFSM
from app.bot.keyboards.assignee_pick import build_assignee_picker
from app.bot.keyboards.author_review import build_author_card_for_status
from app.bot.keyboards.deadline import build_deadline_picker
from app.bot.premium_emoji import EID
from app.bot.services.task_cards import upsert_card
from app.bot.texts.tasks import (
    render_author_live_card,
    render_author_pick_assignee,
    render_author_task_canceled,
)
from app.infrastructure.db.models import Task, User
from app.infrastructure.db.repositories import (
    ChatMembershipRepository,
    ChatRepository,
    TaskRepository,
    UserRepository,
)


log = structlog.get_logger(__name__)
router = Router(name="author_task")


# ── reassign ──────────────────────────────────────────────────────────────
@router.callback_query(AuthorTaskCallback.filter(F.action == "reassign"))
async def on_reassign(
    callback: CallbackQuery,
    callback_data: AuthorTaskCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    task = await _require_own(callback, callback_data.task_id, actor, session)
    if task is None:
        return

    users = UserRepository(session)
    members = ChatMembershipRepository(session)
    mids = await members.list_for_chat(task.chat_id)
    candidates: list[User] = []
    for uid in mids:
        if uid == actor.id:
            continue
        user = await users.get(uid)
        if user is not None:
            candidates.append(user)

    await upsert_card(
        bot=bot,
        task=task,
        user=actor,
        role="author",
        text=render_author_pick_assignee(task),
        markup=build_assignee_picker(task.id, candidates),
        notify=False,
    )
    await callback.answer()


# ── deadline ──────────────────────────────────────────────────────────────
@router.callback_query(AuthorTaskCallback.filter(F.action == "deadline"))
async def on_deadline(
    callback: CallbackQuery,
    callback_data: AuthorTaskCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    task = await _require_own(callback, callback_data.task_id, actor, session)
    if task is None:
        return
    if callback.message is not None:
        with suppress(TelegramBadRequest):
            await callback.message.edit_reply_markup(reply_markup=build_deadline_picker(task.id))
    await callback.answer()


@router.callback_query(DeadlinePresetCallback.filter())
async def on_deadline_preset(
    callback: CallbackQuery,
    callback_data: DeadlinePresetCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
    state: FSMContext,
) -> None:
    tasks_repo = TaskRepository(session)
    task = await tasks_repo.get(callback_data.task_id)
    if task is None or task.author_user_id != actor.id:
        await callback.answer("Задача недоступна.", show_alert=True)
        return

    preset = callback_data.preset
    if preset == "manual":
        await state.set_state(DeadlineInputFSM.waiting_for_value)
        await state.update_data(task_id=task.id)
        try:
            await bot.send_message(
                chat_id=actor.telegram_user_id,
                text="Напишите срок одним сообщением (например: «завтра 18:00», «в пятницу», «через 3 дня»).",
                reply_markup=ForceReply(selective=False, input_field_placeholder="Срок"),
            )
        except (TelegramBadRequest, TelegramForbiddenError):
            pass
        await callback.answer()
        return

    new_dl = _preset_to_datetime(preset)
    if preset == "clear":
        task.deadline_at = None
    else:
        if new_dl is None:
            await callback.answer("Некорректный пресет.", show_alert=True)
            return
        task.deadline_at = new_dl
    await _refresh_author_card(bot, session, task, actor)
    await callback.answer("Срок обновлён")


@router.message(DeadlineInputFSM.waiting_for_value, F.chat.type == "private", F.text)
async def on_deadline_manual(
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
    tasks_repo = TaskRepository(session)
    task = await tasks_repo.get(task_id)
    if task is None or task.author_user_id != actor.id:
        return

    parsed = dateparser.parse(
        message.text or "",
        settings={"PREFER_DATES_FROM": "future", "RETURN_AS_TIMEZONE_AWARE": False},
        languages=["ru", "en"],
    )
    now_plus = datetime.now() + timedelta(minutes=1)
    if parsed is None or parsed <= now_plus:
        await message.answer(
            "Не могу разобрать дату. Попробуйте, например: «завтра 18:00», «в пятницу», «через 3 дня».",
        )
        return

    task.deadline_at = parsed
    with suppress(TelegramBadRequest, TelegramForbiddenError):
        await message.delete()
    await _refresh_author_card(bot, session, task, actor)


# ── cancel ────────────────────────────────────────────────────────────────
_CONFIRM_CANCEL_MARKUP = None


def _confirm_cancel(task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(
            text="Подтвердить отмену",
            callback_data=AuthorTaskCallback(action="cancel_confirm", task_id=task_id).pack(),
            icon_custom_emoji_id=EID.CROSS,
        )
    ], [
        InlineKeyboardButton(
            text="Нет, не отменять",
            callback_data=HomeCallback(action="menu").pack(),
            icon_custom_emoji_id=EID.ARROW_DOWN,
        )
    ]])


@router.callback_query(AuthorTaskCallback.filter(F.action == "cancel"))
async def on_cancel_ask(
    callback: CallbackQuery,
    callback_data: AuthorTaskCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    task = await _require_own(callback, callback_data.task_id, actor, session)
    if task is None:
        return
    if callback.message is not None:
        with suppress(TelegramBadRequest):
            await callback.message.edit_reply_markup(reply_markup=_confirm_cancel(task.id))
    await callback.answer()


@router.callback_query(AuthorTaskCallback.filter(F.action == "cancel_confirm"))
async def on_cancel_confirm(
    callback: CallbackQuery,
    callback_data: AuthorTaskCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    svc = TaskStateService(session)
    try:
        result = await svc.cancel(task_id=callback_data.task_id, actor_user_id=actor.id)
    except DomainError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    task = result.task
    # edit карточки автора финалом
    await upsert_card(
        bot=bot,
        task=task,
        user=actor,
        role="author",
        text=render_author_task_canceled(task),
        markup=None,
        notify=False,
    )
    await callback.answer("Отменено")


# ── helpers ───────────────────────────────────────────────────────────────
async def _require_own(
    callback: CallbackQuery, task_id: int, actor: User, session: AsyncSession,
) -> Task | None:
    tasks = TaskRepository(session)
    task = await tasks.get(task_id)
    if task is None or task.author_user_id != actor.id:
        await callback.answer("Задача недоступна.", show_alert=True)
        return None
    return task


async def _refresh_author_card(bot: Bot, session: AsyncSession, task: Task, actor: User) -> None:
    users = UserRepository(session)
    assignee = await users.get(task.assignee_user_id) if task.assignee_user_id else None
    await upsert_card(
        bot=bot,
        task=task,
        user=actor,
        role="author",
        text=render_author_live_card(task, assignee),
        markup=build_author_card_for_status(task.status, task.id),
        notify=False,
    )


def _preset_to_datetime(preset: str) -> datetime | None:
    now = datetime.now().replace(second=0, microsecond=0)
    if preset == "today_18":
        return now.replace(hour=18, minute=0)
    if preset == "tomorrow_18":
        return (now + timedelta(days=1)).replace(hour=18, minute=0)
    if preset == "plus3d":
        return now + timedelta(days=3)
    if preset == "plus7d":
        return now + timedelta(days=7)
    if preset == "plus14d":
        return now + timedelta(days=14)
    return None
