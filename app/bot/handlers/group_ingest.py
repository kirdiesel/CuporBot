"""Обработка сообщений в рабочих чатах (v2: multi-task).

Логика:
    1. IngestService возвращает IngestOutcome с batch.detections (0..N).
    2. Для каждой задачи с confidence >= auto_threshold запускаем
       CreateAndDispatchUseCase. Создаются все уверенные задачи одного
       сообщения.
    3. Если в батче ровно ОДНА задача и её confidence в окне ask..auto —
       отправляем автору ambiguity prompt (UC-2.5).
    4. Если хотя бы одна задача реально создана — ставим реакцию 👌 на
       исходное сообщение (одна реакция на сообщение независимо от
       количества задач).
"""
from __future__ import annotations

from contextlib import suppress

import structlog
from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from aiogram.types import Message, ReactionTypeEmoji
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ingest import IngestService
from app.application.tasks.create_and_dispatch import CreateAndDispatchUseCase
from app.config import Settings, load_from_ini
from app.infrastructure.ai import TaskDetector

log = structlog.get_logger(__name__)

router = Router(name="group_ingest")
router.message.filter(F.chat.type.in_({"group", "supergroup"}))


_SETTINGS_CACHE: Settings | None = None


def _threshold_auto() -> float:
    global _SETTINGS_CACHE
    if _SETTINGS_CACHE is None:
        _SETTINGS_CACHE = load_from_ini()
    return _SETTINGS_CACHE.ai.confidence_auto


def _threshold_ask() -> float:
    global _SETTINGS_CACHE
    if _SETTINGS_CACHE is None:
        _SETTINGS_CACHE = load_from_ini()
    return _SETTINGS_CACHE.ai.confidence_ask


@router.message(F.text)
async def on_group_text_message(
    message: Message,
    bot: Bot,
    session: AsyncSession,
    detector: TaskDetector,
) -> None:
    if message.from_user is None or message.from_user.is_bot:
        return
    if message.chat is None or not message.text:
        return

    reply_text: str | None = None
    reply_to_id: int | None = None
    reply_author_username: str | None = None
    reply_author_full_name: str | None = None
    if message.reply_to_message is not None:
        reply_text = message.reply_to_message.text or message.reply_to_message.caption
        reply_to_id = message.reply_to_message.message_id
        if message.reply_to_message.from_user is not None:
            reply_author_username = message.reply_to_message.from_user.username
            reply_author_full_name = message.reply_to_message.from_user.full_name

    ingest = IngestService(session, detector)
    outcome = await ingest.handle_group_message(
        telegram_chat_id=message.chat.id,
        chat_title=message.chat.title,
        telegram_message_id=message.message_id,
        sender_telegram_user_id=message.from_user.id,
        sender_username=message.from_user.username,
        sender_full_name=message.from_user.full_name,
        text=message.text,
        reply_text=reply_text,
        reply_to_message_id=reply_to_id,
        reply_author_username=reply_author_username,
        reply_author_full_name=reply_author_full_name,
        raw_payload=None,
    )

    if outcome is None or not outcome.created:
        return
    if not outcome.detections:
        return

    auto_threshold = _threshold_auto()
    ask_threshold = _threshold_ask()

    # Разделяем задачи по уверенности.
    confident = [d for d in outcome.detections if d.confidence >= auto_threshold]
    maybe = [d for d in outcome.detections if ask_threshold <= d.confidence < auto_threshold]

    # UC-2.5: если автосоздавать нечего, но ровно одна задача «на пороге» —
    # ambiguity prompt автору в ЛС. При нескольких задачах в батче
    # ambiguity не показываем (чтобы не стрелять в автора N prompts'ами).
    if not confident and len(maybe) == 1:
        from contextlib import suppress as _sup

        from app.bot.keyboards.ambiguity import build_ambiguity_prompt
        from app.bot.texts.tasks import render_ambiguity_prompt
        det = maybe[0]
        with _sup(TelegramBadRequest, TelegramForbiddenError):
            await bot.send_message(
                chat_id=outcome.sender.telegram_user_id,
                text=render_ambiguity_prompt(
                    det.task_summary or "",
                    outcome.message.text or "",
                ),
                parse_mode="HTML",
                reply_markup=build_ambiguity_prompt(outcome.message.id),
            )
        log.info("ingest.ambiguous", confidence=det.confidence)
        return

    if not confident:
        return

    use_case = CreateAndDispatchUseCase(session, bot)
    any_created = False
    for det in confident:
        dispatch_outcome = await use_case.run(outcome, detection=det)
        if dispatch_outcome is not None:
            any_created = True
            log.info(
                "dispatch.done",
                task_id=dispatch_outcome.task.id,
                reason=dispatch_outcome.reason,
                dm=dispatch_outcome.dm_delivered,
            )

    if any_created:
        with suppress(TelegramBadRequest, TelegramForbiddenError):
            await bot.set_message_reaction(
                chat_id=message.chat.id,
                message_id=message.message_id,
                reaction=[ReactionTypeEmoji(emoji="👌")],
            )
