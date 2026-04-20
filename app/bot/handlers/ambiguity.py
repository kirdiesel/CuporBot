"""UC-2.5 — уточнение у автора в ЛС для промежуточных confidence."""
from __future__ import annotations

from contextlib import suppress

import structlog
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ingest import IngestOutcome, IngestService
from app.application.tasks.create_and_dispatch import CreateAndDispatchUseCase
from app.bot.callback_data import AmbiguityCallback
from app.bot.premium_emoji import EID, pe
from app.infrastructure.ai import TaskDetector
from app.infrastructure.db.models import User
from app.infrastructure.db.repositories import MessageRepository


log = structlog.get_logger(__name__)
router = Router(name="ambiguity")


@router.callback_query(AmbiguityCallback.filter(F.action == "skip"))
async def on_skip(
    callback: CallbackQuery, callback_data: AmbiguityCallback, actor: User,
) -> None:
    if callback.message is not None:
        with suppress(TelegramBadRequest):
            await callback.message.edit_text(
                f"{pe(EID.CROSS)} Пропустил — задача не создана.",
                parse_mode="HTML",
                reply_markup=None,
            )
    await callback.answer()


@router.callback_query(AmbiguityCallback.filter(F.action == "create"))
async def on_create(
    callback: CallbackQuery,
    callback_data: AmbiguityCallback,
    session: AsyncSession,
    actor: User,
    bot: Bot,
    detector: TaskDetector,
) -> None:
    # Сразу снимаем кнопки у ambiguity-prompt, чтобы повторный клик не сработал.
    if callback.message is not None:
        with suppress(TelegramBadRequest):
            await callback.message.edit_reply_markup(reply_markup=None)

    msgs = MessageRepository(session)
    msg = await msgs.get(callback_data.message_id)
    if msg is None:
        await callback.answer("Сообщение уже недоступно.", show_alert=True)
        return

    # Ingest повторно — это не создаст дубль, дёрнет detector с прошлым
    # контекстом, результат уже закэширован в ai_decision_logs.
    from app.infrastructure.db.repositories import ChatRepository, UserRepository
    chats = ChatRepository(session)
    users = UserRepository(session)
    chat = await chats.get(msg.chat_id)
    sender = await users.get(msg.sender_user_id) if msg.sender_user_id else None
    if chat is None or sender is None:
        await callback.answer("Не хватает данных чата.", show_alert=True)
        return

    # Форсим детекцию заново — и это даст свежий DetectionResult
    ingest = IngestService(session, detector)
    outcome = await ingest.handle_group_message(
        telegram_chat_id=chat.telegram_chat_id,
        chat_title=chat.title,
        telegram_message_id=msg.telegram_message_id,
        sender_telegram_user_id=sender.telegram_user_id,
        sender_username=sender.username,
        sender_full_name=sender.full_name,
        text=msg.text,
        reply_text=None,
        reply_to_message_id=msg.reply_to_message_id,
        raw_payload=msg.raw_payload,
    )
    if outcome is None:
        await callback.answer("Не смог пересобрать контекст.", show_alert=True)
        return

    # Подхватываем первую задачу batch'а и форсим is_task=True, чтобы
    # use-case отработал даже если confidence ниже auto-порога.
    if not outcome.detections:
        await callback.answer("Больше не могу разобрать это сообщение как задачу.", show_alert=True)
        return
    det = outcome.detections[0]
    det.is_task = True
    outcome.created = True

    use_case = CreateAndDispatchUseCase(session, bot)
    result = await use_case.run(outcome, detection=det)

    # Реакция на исходное сообщение в чате — подтверждает, что бот зарегистрировал задачу.
    if result is not None:
        from aiogram.exceptions import TelegramForbiddenError
        from aiogram.types import ReactionTypeEmoji
        with suppress(TelegramBadRequest, TelegramForbiddenError):
            await bot.set_message_reaction(
                chat_id=chat.telegram_chat_id,
                message_id=msg.telegram_message_id,
                reaction=[ReactionTypeEmoji(emoji="👌")],
            )

    if callback.message is not None:
        with suppress(TelegramBadRequest):
            await callback.message.edit_text(
                f"{pe(EID.CHECK)} Задача создана.",
                parse_mode="HTML",
                reply_markup=None,
            )
    await callback.answer("Создаю")
