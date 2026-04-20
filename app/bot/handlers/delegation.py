"""UC-9 Delegation: исполнитель предлагает нового, автор подтверждает/отклоняет."""
from __future__ import annotations

from contextlib import suppress
from html import escape

import structlog
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.fsm.context import FSMContext
from aiogram.filters.callback_data import CallbackData
from aiogram.types import (
    CallbackQuery,
    ForceReply,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.tasks.state_service import TaskStateService
from app.bot.callback_data import TaskCallback
from app.bot.fsm.groups import DelegationFSM
from app.bot.premium_emoji import EID, pe
from app.bot.services.task_cards import upsert_card
from app.bot.texts.tasks import render_author_live_card, render_executor_card_sent
from app.bot.keyboards.task_card import build_executor_card_sent
from app.bot.keyboards.author_review import build_author_card_for_status
from app.domain import TaskEventType
from app.infrastructure.db.models import Task, User
from app.infrastructure.db.repositories import (
    ChatMembershipRepository,
    TaskEventRepository,
    TaskRepository,
    UserRepository,
)


log = structlog.get_logger(__name__)
router = Router(name="delegation")


class DelegationCallback(CallbackData, prefix="deleg_v1"):
    action: str   # approve | reject
    task_id: int
    candidate_user_id: int


@router.callback_query(TaskCallback.filter(F.action == "delegate"))
async def on_start_delegate(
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

    await state.set_state(DelegationFSM.waiting_for_reason)
    await state.update_data(task_id=task.id)
    with suppress(TelegramBadRequest, TelegramForbiddenError):
        await bot.send_message(
            chat_id=actor.telegram_user_id,
            text=(
                f"{pe(EID.PEOPLE)} Кому передать задачу <b>#{task.id}</b>? "
                "Напишите <b>@username</b> и причину одним сообщением."
            ),
            parse_mode="HTML",
            reply_markup=ForceReply(selective=False, input_field_placeholder="@username — причина"),
        )
    await callback.answer()


@router.message(DelegationFSM.waiting_for_reason, F.chat.type == "private", F.text)
async def on_reason_text(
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

    text = (message.text or "").strip()
    # Парсим @username + причину
    import re
    m = re.match(r"^@?(?P<user>[A-Za-z][A-Za-z0-9_]{3,})\s*[-—:]?\s*(?P<why>.*)$", text)
    if not m:
        await message.answer("Не распознал формат. Пример: <code>@ivan — срочный проект</code>.", parse_mode="HTML")
        return
    username = m.group("user").lower()
    reason = (m.group("why") or "").strip() or "(без причины)"

    tasks_repo = TaskRepository(session)
    users_repo = UserRepository(session)
    members = ChatMembershipRepository(session)
    events = TaskEventRepository(session)

    task = await tasks_repo.get(task_id)
    if task is None:
        return

    member_ids = await members.list_for_chat(task.chat_id)
    candidate: User | None = None
    for uid in member_ids:
        u = await users_repo.get(uid)
        if u and u.username and u.username.lower() == username:
            candidate = u
            break
    if candidate is None:
        await message.answer(
            f"@{escape(username)} ещё не писал в этот чат — я не могу его назначить.",
            parse_mode="HTML",
        )
        return

    await events.append(
        task_id=task.id,
        event_type=TaskEventType.DELEGATION_PROPOSED,
        actor_user_id=actor.id,
        payload={"candidate_user_id": candidate.id, "reason": reason},
    )

    with suppress(Exception):  # noqa: BLE001
        await message.delete()
    await message.answer(f"{pe(EID.CHECK)} Предложение передал автору.", parse_mode="HTML")

    author = await users_repo.get(task.author_user_id) if task.author_user_id else None
    if author is None:
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="Подтвердить передачу",
                callback_data=DelegationCallback(
                    action="approve", task_id=task.id, candidate_user_id=candidate.id,
                ).pack(),
                icon_custom_emoji_id=EID.CHECK,
            )
        ],
        [
            InlineKeyboardButton(
                text="Отклонить",
                callback_data=DelegationCallback(
                    action="reject", task_id=task.id, candidate_user_id=candidate.id,
                ).pack(),
                icon_custom_emoji_id=EID.CROSS,
            )
        ],
    ])
    with suppress(TelegramBadRequest, TelegramForbiddenError):
        await bot.send_message(
            chat_id=author.telegram_user_id,
            text=(
                f"{pe(EID.PEOPLE)} <b>@{escape(actor.username or actor.full_name or 'исполнитель')}"
                f"</b> предлагает передать задачу <b>#{task.id}</b> на "
                f"<b>@{escape(candidate.username or candidate.full_name or 'нового')}</b>.\n\n"
                f"<i>Причина:</i>\n<blockquote>{escape(reason)}</blockquote>"
            ),
            parse_mode="HTML",
            reply_markup=kb,
        )


@router.callback_query(DelegationCallback.filter(F.action == "reject"))
async def on_reject(
    callback: CallbackQuery,
    callback_data: DelegationCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    tasks_repo = TaskRepository(session)
    events = TaskEventRepository(session)
    users_repo = UserRepository(session)
    task = await tasks_repo.get(callback_data.task_id)
    if task is None or task.author_user_id != actor.id:
        await callback.answer("Задача недоступна.", show_alert=True)
        return

    await events.append(
        task_id=task.id,
        event_type=TaskEventType.DELEGATION_REJECTED,
        actor_user_id=actor.id,
        payload={"candidate_user_id": callback_data.candidate_user_id},
    )
    assignee = await users_repo.get(task.assignee_user_id) if task.assignee_user_id else None
    if callback.message is not None:
        with suppress(TelegramBadRequest):
            await callback.message.edit_text(
                f"{pe(EID.CROSS)} Передача задачи <b>#{task.id}</b> отклонена.",
                parse_mode="HTML",
                reply_markup=None,
            )
    if assignee is not None:
        with suppress(TelegramBadRequest, TelegramForbiddenError):
            await bot.send_message(
                chat_id=assignee.telegram_user_id,
                text=f"{pe(EID.CROSS)} Автор отклонил передачу задачи <b>#{task.id}</b>. Продолжайте.",
                parse_mode="HTML",
            )
    await callback.answer("Отклонено")


@router.callback_query(DelegationCallback.filter(F.action == "approve"))
async def on_approve(
    callback: CallbackQuery,
    callback_data: DelegationCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
) -> None:
    tasks_repo = TaskRepository(session)
    users_repo = UserRepository(session)
    events = TaskEventRepository(session)
    task = await tasks_repo.get(callback_data.task_id)
    if task is None or task.author_user_id != actor.id:
        await callback.answer("Задача недоступна.", show_alert=True)
        return

    old_assignee = await users_repo.get(task.assignee_user_id) if task.assignee_user_id else None
    new_user = await users_repo.get(callback_data.candidate_user_id)
    if new_user is None:
        await callback.answer("Кандидат больше не доступен.", show_alert=True)
        return

    # Сначала аккуратно тушим старую карточку исполнителя, пока мы ещё знаем
    # executor_dm_message_id. Потом уже обнуляем и шлём новую новому исполнителю.
    if old_assignee is not None and task.executor_dm_message_id is not None:
        from contextlib import suppress as _suppress
        from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
        with _suppress(TelegramBadRequest, TelegramForbiddenError):
            await bot.edit_message_text(
                chat_id=old_assignee.telegram_user_id,
                message_id=task.executor_dm_message_id,
                text=f"{pe(EID.PEOPLE)} Задача <b>#{task.id}</b> передана другому исполнителю.",
                parse_mode="HTML",
                reply_markup=None,
            )

    task.assignee_user_id = new_user.id
    await events.append(
        task_id=task.id,
        event_type=TaskEventType.DELEGATION_APPROVED,
        actor_user_id=actor.id,
        payload={"candidate_user_id": new_user.id},
    )
    await events.append(
        task_id=task.id,
        event_type=TaskEventType.ASSIGNEE_CHANGED,
        actor_user_id=actor.id,
        payload={"new_assignee_user_id": new_user.id},
    )

    # Возвращаем task в SENT (после делегирования новый исполнитель принимает
    # заново). Сбрасываем executor_dm_message_id, чтобы upsert_card(notify=True)
    # создал свежую карточку новому.
    task.status = "sent"
    task.executor_dm_message_id = None

    with suppress(TelegramBadRequest):
        if callback.message is not None:
            await callback.message.edit_text(
                f"{pe(EID.CHECK)} Передача подтверждена. Задача уходит @"
                f"{escape(new_user.username or '')}.",
                parse_mode="HTML",
                reply_markup=None,
            )

    # Новому — карточка SENT (notify=True).
    await upsert_card(
        bot=bot, task=task, user=new_user, role="executor",
        text=render_executor_card_sent(task, actor),
        markup=build_executor_card_sent(task.id),
        notify=True,
    )
    # Автору — живая карточка обновляется под нового исполнителя.
    await upsert_card(
        bot=bot, task=task, user=actor, role="author",
        text=render_author_live_card(task, new_user),
        markup=build_author_card_for_status(task.status, task.id),
        notify=False,
    )
    # Старому исполнителю — короткое уведомление.
    if old_assignee is not None:
        with suppress(TelegramBadRequest, TelegramForbiddenError):
            await bot.send_message(
                chat_id=old_assignee.telegram_user_id,
                text=f"{pe(EID.PEOPLE)} Задача <b>#{task.id}</b> передана другому исполнителю.",
                parse_mode="HTML",
            )
    await callback.answer("Подтверждено")
