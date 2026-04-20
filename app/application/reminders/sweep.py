"""Периодический sweep напоминаний.

Подход: один interval-job каждые 60 сек. Для каждой open-задачи считаем,
какие reminder-ключи уже должны были уйти, и отправляем те, что ещё не в
sent_reminders (UNIQUE (task_id, reminder_key)).

Почему sweep, а не per-task job:
    - не упираемся в pickle-ability callable для SQLAlchemyJobStore;
    - рестарт бота не теряет напоминания — они просто отправятся при
      следующем тике;
    - один и тот же код покрывает touch-цепочку, deadline-цепочку и
      acceptance-таймеры.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import structlog
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.texts import reminders as texts
from app.domain import (
    DEFAULT_DEADLINE_POLICY,
    DEFAULT_TOUCH_POLICY,
    TaskEventType,
)
from app.infrastructure.db.models import Task
from app.infrastructure.db.repositories import (
    SentReminderRepository,
    TaskEventRepository,
    TaskRepository,
    UserRepository,
)


log = structlog.get_logger(__name__)


async def sweep_once(session_factory: async_sessionmaker, bot: Bot) -> None:
    """Один проход: находим, что должно быть отправлено, шлём, помечаем."""
    async with session_factory() as session:
        try:
            await _sweep_in_session(session, bot)
            await _maybe_send_weekly_reports(session, bot)
            await _maybe_decay_signals(session)
            await session.commit()
        except Exception:
            await session.rollback()
            log.exception("reminder_sweep.failed")


async def _sweep_in_session(session: AsyncSession, bot: Bot) -> None:
    tasks_repo = TaskRepository(session)
    events_repo = TaskEventRepository(session)
    sent_repo = SentReminderRepository(session)
    users_repo = UserRepository(session)

    # Берём все открытые задачи одним запросом
    stmt = select(Task).where(Task.status.in_([
        "new", "sent", "in_progress", "rework", "awaiting_acceptance",
    ]))
    open_tasks = list((await session.execute(stmt)).scalars().all())

    now = datetime.now()
    tp = DEFAULT_TOUCH_POLICY
    dp = DEFAULT_DEADLINE_POLICY

    for task in open_tasks:
        author = await users_repo.get(task.author_user_id) if task.author_user_id else None
        assignee = await users_repo.get(task.assignee_user_id) if task.assignee_user_id else None

        # --- touch-цепочка: от TASK_SENT ---
        sent_ev = await events_repo.latest(task_id=task.id, event_type=TaskEventType.TASK_SENT)
        if sent_ev is not None and task.status in {"sent", "in_progress", "rework"}:
            sent_at = sent_ev.created_at
            if assignee is not None and _is_due(now, sent_at, tp.touch_1):
                await _send(session, bot, sent_repo, task.id, "touch_1",
                            chat_id=assignee.telegram_user_id, text=texts.touch_1(task))
            if assignee is not None and _is_due(now, sent_at, tp.touch_2):
                await _send(session, bot, sent_repo, task.id, "touch_2",
                            chat_id=assignee.telegram_user_id, text=texts.touch_2(task))
            if author is not None and assignee is not None and _is_due(now, sent_at, tp.touch_author):
                await _send(session, bot, sent_repo, task.id, "touch_author",
                            chat_id=author.telegram_user_id,
                            text=texts.touch_author(task, assignee))

        # --- acceptance-таймеры: от TASK_SUBMITTED ---
        if task.status == "awaiting_acceptance":
            subm_ev = await events_repo.latest(task_id=task.id, event_type=TaskEventType.TASK_SUBMITTED)
            if subm_ev is not None and author is not None and assignee is not None:
                submitted_at = subm_ev.created_at
                if _is_due(now, submitted_at, tp.acceptance_warn_1):
                    await _send(session, bot, sent_repo, task.id, "acceptance_warn_1",
                                chat_id=author.telegram_user_id,
                                text=texts.acceptance_warn(task, assignee))
                if _is_due(now, submitted_at, tp.acceptance_warn_2):
                    await _send(session, bot, sent_repo, task.id, "acceptance_warn_2",
                                chat_id=author.telegram_user_id,
                                text=texts.acceptance_warn(task, assignee))

        # --- deadline-цепочка ---
        dl = task.deadline_at
        if dl is not None and task.status in {"sent", "in_progress", "rework"}:
            if assignee is not None and _within(now, dl - dp.warn_before):
                await _send(session, bot, sent_repo, task.id, "deadline_warn",
                            chat_id=assignee.telegram_user_id, text=texts.deadline_warn(task))
            if assignee is not None and _within(now, dl, tolerance=dp.at_window):
                await _send(session, bot, sent_repo, task.id, "deadline_at",
                            chat_id=assignee.telegram_user_id, text=texts.deadline_at(task))
                if author is not None:
                    await _send(session, bot, sent_repo, task.id, "deadline_at_author",
                                chat_id=author.telegram_user_id, text=texts.deadline_at(task))
            if now >= dl + dp.overdue_after:
                if not task.is_overdue:
                    task.is_overdue = True
                if assignee is not None:
                    await _send(session, bot, sent_repo, task.id, "overdue",
                                chat_id=assignee.telegram_user_id, text=texts.overdue(task))
            if author is not None and assignee is not None and now >= dl + dp.author_escalation_after:
                await _send(session, bot, sent_repo, task.id, "overdue_author",
                            chat_id=author.telegram_user_id,
                            text=texts.overdue_author(task, assignee))


def _is_due(now: datetime, anchor: datetime, delta: timedelta) -> bool:
    return now >= anchor + delta


def _within(now: datetime, target: datetime, *, tolerance: timedelta | None = None) -> bool:
    """Мы прошли target хотя бы на ноль секунд (т.е. время подошло)."""
    if tolerance is None:
        return now >= target
    return now >= target - tolerance


async def _send(
    session: AsyncSession,
    bot: Bot,
    sent_repo: SentReminderRepository,
    task_id: int,
    key: str,
    *,
    chat_id: int,
    text: str,
) -> None:
    """Идемпотентно: только если ещё не отправляли."""
    marked = await sent_repo.mark_if_new(task_id=task_id, reminder_key=key)
    if not marked:
        return
    try:
        await bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML")
    except (TelegramBadRequest, TelegramForbiddenError) as exc:
        log.info("reminder.send_failed", task_id=task_id, key=key, error=str(exc))


async def _maybe_send_weekly_reports(session: AsyncSession, bot: Bot) -> None:
    """Автоотправка еженедельных отчётов по chat_settings.

    Идемпотентность: ключ `weekly_{chat_id}_{iso_year}_{iso_week}` в
    sent_reminders, с «виртуальной» привязкой к task_id=0 нельзя (FK). Поэтому
    храним в task_events chat-level — нет. Самый простой путь: заводим
    sent_reminders на самый ранний task.id этого чата (гарантированно существует,
    если было хоть одно поручение). Если задач нет — нечего и отправлять.
    """
    from sqlalchemy import select as sa_select

    from app.infrastructure.db.models import Chat, ChatSettings, Task

    settings_rows = (await session.execute(sa_select(ChatSettings))).scalars().all()
    if not settings_rows:
        return

    now = datetime.now()
    iso = now.isocalendar()

    for cs in settings_rows:
        if not cs.weekly_report_enabled:
            continue
        if cs.weekly_report_day is None:
            continue
        if int(cs.weekly_report_day) != now.weekday():
            continue
        target_time = cs.weekly_report_time or "10:00"
        try:
            h, m = target_time.split(":")
            if not (now.hour > int(h) or (now.hour == int(h) and now.minute >= int(m))):
                continue
        except Exception:
            continue

        chat = await session.get(Chat, cs.chat_id)
        if chat is None or not chat.is_tracked:
            continue

        # Берём первую по времени задачу этого чата как «якорь» для sent_reminders.
        anchor_stmt = (
            sa_select(Task).where(Task.chat_id == chat.id).order_by(Task.id).limit(1)
        )
        anchor = (await session.execute(anchor_stmt)).scalar_one_or_none()
        if anchor is None:
            continue
        key = f"weekly_{chat.id}_{iso.year}_{iso.week:02d}"
        sent_repo = SentReminderRepository(session)
        if not await sent_repo.mark_if_new(task_id=anchor.id, reminder_key=key):
            continue

        # Получатель — тот, кто добавил бота
        if chat.added_by_user_id is None:
            continue
        from app.infrastructure.db.models import User as UserModel
        recipient = await session.get(UserModel, chat.added_by_user_id)
        if recipient is None:
            continue

        from app.application.reports.weekly import build_weekly_report
        report = await build_weekly_report(session, chat=chat, period_days=7)
        try:
            await bot.send_message(
                chat_id=recipient.telegram_user_id,
                text=report.text_html,
                parse_mode="HTML",
            )
        except (TelegramBadRequest, TelegramForbiddenError) as exc:
            log.info("weekly_report.send_failed", chat_id=chat.id, error=str(exc))


async def _maybe_decay_signals(session: AsyncSession) -> None:
    """Decay весов user_signals раз в сутки: weight *= 0.98, удалить < 0.1."""
    from sqlalchemy import delete as sa_delete
    from sqlalchemy import text as sa_text
    from sqlalchemy import select as sa_select

    from app.infrastructure.db.models import BotState, UserSignal

    state = await session.get(BotState, 1)
    now = datetime.now()
    if state is None:
        state = BotState(id=1, last_decay_at=now)
        session.add(state)
        return

    if state.last_decay_at is not None and now - state.last_decay_at < timedelta(hours=24):
        return

    await session.execute(sa_text("UPDATE user_signals SET weight = weight * 0.98"))
    await session.execute(sa_delete(UserSignal).where(UserSignal.weight < 0.1))
    state.last_decay_at = now
    log.info("user_signals.decay.done")
