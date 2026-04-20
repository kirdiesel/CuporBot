"""UC-3B — picker исполнителя в ЛС автора.

После клика кнопка picker'а сменяется на живую карточку задачи (в том же
сообщении) — это и есть «не плодить». Если DM-исполнителю не прошла, в
карточке автор видит статус NEW / dm_blocked.
"""
from __future__ import annotations

from contextlib import suppress

import structlog
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ForceReply, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.tasks.state_service import DomainError, TaskStateService
from app.bot.callback_data import AssigneeCallback
from app.bot.fsm.groups import AssigneePickFSM
from app.bot.keyboards.author_review import build_author_card_for_status
from app.bot.keyboards.group_card import build_group_phase_a
from app.bot.keyboards.task_card import build_executor_card_sent
from app.bot.services.group_card import upsert_group_card
from app.bot.services.task_cards import upsert_card
from app.bot.texts.group_card import render_group_phase_a
from app.bot.texts.tasks import (
    render_author_live_card,
    render_author_pick_manual_not_found,
    render_author_pick_manual_prompt,
    render_author_task_waiting_chat,
    render_executor_card_sent,
)
from app.infrastructure.db.models import Task, User
from app.infrastructure.db.repositories import (
    ChatMembershipRepository,
    ChatRepository,
    TaskRepository,
    UserRepository,
)


log = structlog.get_logger(__name__)
router = Router(name="assignee_pick")
# Router-уровневый filter убран — проверка в handler'ах.


@router.callback_query(AssigneeCallback.filter(F.action == "pick"))
async def on_pick(
    callback: CallbackQuery,
    callback_data: AssigneeCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    task = await _require_task(callback_data.task_id, actor, session, callback)
    if task is None:
        return

    try:
        user_db_id = int(callback_data.value)
    except ValueError:
        await callback.answer("Некорректный выбор", show_alert=True)
        return
    users = UserRepository(session)
    assignee = await users.get(user_db_id)
    if assignee is None:
        await callback.answer("Пользователь не найден.", show_alert=True)
        return

    await _assign_and_dispatch(task=task, author=actor, assignee=assignee, session=session, bot=bot)
    await callback.answer("Назначено")


@router.callback_query(AssigneeCallback.filter(F.action == "manual"))
async def on_manual(
    callback: CallbackQuery,
    callback_data: AssigneeCallback,
    session: AsyncSession,
    actor: User,
    state: FSMContext,
    bot: Bot,
) -> None:
    task = await _require_task(callback_data.task_id, actor, session, callback)
    if task is None:
        return
    await state.set_state(AssigneePickFSM.waiting_for_username)
    await state.update_data(task_id=task.id)
    if callback.message is not None:
        with suppress(TelegramBadRequest, TelegramForbiddenError):
            await bot.send_message(
                chat_id=callback.message.chat.id,
                text=render_author_pick_manual_prompt(task),
                parse_mode="HTML",
                reply_markup=ForceReply(selective=False, input_field_placeholder="@username"),
            )
    await callback.answer()


@router.message(AssigneePickFSM.waiting_for_username, F.chat.type == "private", F.text)
async def on_manual_username_input(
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

    tasks = TaskRepository(session)
    users = UserRepository(session)
    task = await tasks.get(task_id)
    if task is None or task.author_user_id != actor.id:
        return

    username = (message.text or "").strip().lstrip("@").lower()
    if not username:
        await message.answer("Не распознал username.")
        return

    members = ChatMembershipRepository(session)
    member_ids = await members.list_for_chat(task.chat_id)
    assignee = None
    for uid in member_ids:
        user = await users.get(uid)
        if user and user.username and user.username.lower() == username:
            assignee = user
            break
    if assignee is None:
        await message.answer(render_author_pick_manual_not_found(username), parse_mode="HTML")
        return

    # Убираем пользовательское сообщение-ввод — оно «техническое».
    with suppress(TelegramBadRequest, TelegramForbiddenError):
        await message.delete()

    await _assign_and_dispatch(task=task, author=actor, assignee=assignee, session=session, bot=bot)


@router.callback_query(AssigneeCallback.filter(F.action == "let_anyone"))
async def on_let_anyone(
    callback: CallbackQuery,
    callback_data: AssigneeCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    task = await _require_task(callback_data.task_id, actor, session, callback)
    if task is None:
        return

    # Список кандидатов — все участники чата кроме автора (для тегов в карточке).
    users_repo = UserRepository(session)
    members_repo = ChatMembershipRepository(session)
    mids = await members_repo.list_for_chat(task.chat_id)
    candidates: list[User] = []
    for uid in mids:
        if uid == actor.id:
            continue
        u = await users_repo.get(uid)
        if u is not None:
            candidates.append(u)

    chat = await ChatRepository(session).get(task.chat_id)
    me = await bot.me()

    # Публикуем chat-card фазы A с URL-кнопкой deep-link.
    if chat is not None:
        await upsert_group_card(
            bot=bot, task=task, chat=chat,
            text=render_group_phase_a(task, actor, candidates),
            markup=build_group_phase_a(task.id, me.username or ""),
        )

    # Живую карточку автора — «ждёт, пока кто-то возьмёт из чата».
    await upsert_card(
        bot=bot,
        task=task,
        user=actor,
        role="author",
        text=render_author_task_waiting_chat(task),
        markup=None,
        notify=False,
    )
    await callback.answer("Поручение опубликовано в чате.")


@router.callback_query(AssigneeCallback.filter(F.action == "cancel"))
async def on_cancel(
    callback: CallbackQuery,
    callback_data: AssigneeCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    task = await _require_task(callback_data.task_id, actor, session, callback)
    if task is None:
        return

    svc = TaskStateService(session)
    try:
        await svc.cancel(task_id=task.id, actor_user_id=actor.id, reason="author_cancelled_on_pick")
    except DomainError as exc:
        await callback.answer(str(exc), show_alert=True)
        return

    await upsert_card(
        bot=bot,
        task=task,
        user=actor,
        role="author",
        text=render_author_live_card(task, None),
        markup=None,
        notify=False,
    )
    await callback.answer("Отменено")


# ── общая функция ─────────────────────────────────────────────────────────
async def _assign_and_dispatch(
    *,
    task: Task,
    author: User,
    assignee: User,
    session: AsyncSession,
    bot: Bot,
) -> None:
    task.assignee_user_id = assignee.id
    svc = TaskStateService(session)

    exec_id = await upsert_card(
        bot=bot,
        task=task,
        user=assignee,
        role="executor",
        text=render_executor_card_sent(task, author),
        markup=build_executor_card_sent(task.id),
        notify=True,
    )
    dm_ok = exec_id is not None

    if dm_ok:
        await svc.mark_sent(task_id=task.id, actor_user_id=None)
    else:
        await svc.record_dispatch_failed(task_id=task.id, actor_user_id=None, reason="dm_blocked")

    await upsert_card(
        bot=bot,
        task=task,
        user=author,
        role="author",
        text=render_author_live_card(task, assignee),
        markup=build_author_card_for_status(task.status, task.id),
        notify=False,
    )


async def _require_task(
    task_id: int, actor: User, session: AsyncSession, callback: CallbackQuery,
) -> Task | None:
    tasks = TaskRepository(session)
    task = await tasks.get(task_id)
    if task is None or task.author_user_id != actor.id:
        await callback.answer("Поручение недоступно.", show_alert=True)
        return None
    return task
