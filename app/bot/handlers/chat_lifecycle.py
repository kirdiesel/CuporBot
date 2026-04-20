"""my_chat_member — реагируем на добавление/удаление бота в чатах.

Когда бота добавляют:
    1. Upsert Chat.
    2. Запоминаем, кто добавил (Chat.added_by_user_id + chat_memberships).
    3. Пишем в чат короткое приветствие с просьбой настроить в ЛС.

Когда бот «kicked»/«left»:
    1. Chat.is_tracked = False.
"""
from __future__ import annotations

from contextlib import contextmanager

import structlog
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import ChatMemberUpdated
from sqlalchemy.ext.asyncio import AsyncSession


@contextmanager
def suppress_telegram_errors():
    try:
        yield
    except (TelegramBadRequest, TelegramForbiddenError):
        pass

from app.bot.premium_emoji import EID, pe
from app.infrastructure.db.models import User
from app.infrastructure.db.repositories import (
    ChatMembershipRepository,
    ChatRepository,
    UserRepository,
)


router = Router(name="chat_lifecycle")
log = structlog.get_logger(__name__)


_ACTIVE = {"member", "administrator"}
_INACTIVE = {"left", "kicked", "banned"}


@router.my_chat_member(F.chat.type.in_({"group", "supergroup"}))
async def on_my_chat_member(
    event: ChatMemberUpdated,
    bot: Bot,
    session: AsyncSession,
    actor: User | None,
) -> None:
    old_status = event.old_chat_member.status
    new_status = event.new_chat_member.status

    if old_status in _ACTIVE and new_status in _INACTIVE:
        await _handle_leave(event, session)
        return

    if new_status in _ACTIVE:
        await _handle_join(event, bot, session, actor)


async def _handle_join(
    event: ChatMemberUpdated,
    bot: Bot,
    session: AsyncSession,
    actor: User | None,
) -> None:
    chats = ChatRepository(session)
    members = ChatMembershipRepository(session)

    chat = await chats.upsert(
        telegram_chat_id=event.chat.id,
        title=event.chat.title,
        added_by_user_id=actor.id if actor else None,
    )
    chat.is_tracked = True

    # Инициатор сразу становится участником чата в нашей БД.
    if actor is not None:
        await members.ensure(chat.id, actor.id)

    log.info(
        "chat.added",
        chat_id=chat.id,
        telegram_chat_id=event.chat.id,
        title=event.chat.title,
        added_by=actor.telegram_user_id if actor else None,
    )

    # Одно короткое сообщение в групповой чат.
    who = f"@{actor.username}" if actor and actor.username else (actor.full_name if actor else "кто-то")
    text = (
        f"{pe(EID.BOT)} Подключён. {who}, напишите мне в ЛС — настрою чат."
    )
    try:
        await bot.send_message(chat_id=event.chat.id, text=text, parse_mode="HTML")
    except (TelegramBadRequest, TelegramForbiddenError) as exc:
        log.warning("chat.greeting_failed", error=str(exc))

    # Инициатору — короткий onboarding-гайд в ЛС (если ЛС доступна).
    if actor is not None:
        onboarding = (
            f"{pe(EID.BOT)} Спасибо, что добавили меня в «{chat.title or 'чат'}».\n\n"
            f"<b>Как это работает:</b>\n"
            f"{pe(EID.PROFILE)} Пишите поручения привычно — я распознаю.\n"
            f"{pe(EID.PAPERCLIP)} Исполнителю я пришлю карточку сюда, в ЛС.\n"
            f"{pe(EID.WRITE)} Управление задачами — кнопками в этой личке.\n\n"
            f"Настроить режим напоминаний и отчёт: /start → Настройки."
        )
        with suppress_telegram_errors():
            await bot.send_message(chat_id=actor.telegram_user_id, text=onboarding, parse_mode="HTML")


async def _handle_leave(event: ChatMemberUpdated, session: AsyncSession) -> None:
    chats = ChatRepository(session)
    chat = await chats.get_by_telegram_id(event.chat.id)
    if chat is None:
        return
    await chats.set_tracked(chat.id, tracked=False)
    log.info("chat.removed", chat_id=chat.id, telegram_chat_id=event.chat.id)
