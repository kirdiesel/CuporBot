"""CreateAndDispatchUseCase — создание задачи + «живые» карточки в ЛС.

Две карточки на задачу — автору и исполнителю — редактируются in-place по
мере смены статуса. `upsert_card` сохраняет / обновляет их message_id
в tasks.author_dm_message_id / tasks.executor_dm_message_id.

DM before DB сохраняется:
    - если DM исполнителю не доходит → status NEW, picker не нужен (исполнитель
      определён — ждём его /start);
    - автор получает «живую» карточку в статусе NEW → «ждёт, пока откроет ЛС».
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import structlog
from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ingest import IngestOutcome
from app.application.tasks.resolver import resolve_assignee
from app.application.tasks.state_service import TaskStateService
from app.bot.keyboards.assignee_pick import build_assignee_picker
from app.bot.keyboards.author_review import build_author_card_for_status
from app.bot.keyboards.group_card import build_group_phase_b
from app.bot.keyboards.task_card import build_executor_card_sent
from app.bot.services.group_card import upsert_group_card
from app.bot.services.task_cards import upsert_card
from app.bot.texts.group_card import render_group_phase_b
from app.bot.texts.tasks import (
    render_author_live_card,
    render_author_pick_assignee,
    render_executor_card_sent,
)
from app.infrastructure.ai import DetectionResult
from app.infrastructure.db.models import Task, User
from app.infrastructure.db.repositories import ChatMembershipRepository, TaskRepository, UserRepository


log = structlog.get_logger(__name__)


@dataclass(slots=True)
class DispatchOutcome:
    task: Task
    assignee: User | None
    dm_delivered: bool
    reason: str     # "sent" | "self" | "picker_shown" | "dm_blocked"


class CreateAndDispatchUseCase:
    def __init__(self, session: AsyncSession, bot: Bot) -> None:
        self._session = session
        self._bot = bot
        self._tasks = TaskRepository(session)
        self._users = UserRepository(session)
        self._members = ChatMembershipRepository(session)
        self._state = TaskStateService(session)

    async def run(
        self,
        outcome: IngestOutcome,
        detection: DetectionResult | None = None,
    ) -> DispatchOutcome | None:
        """Создаёт одну задачу и делает dispatch.

        `detection` — конкретная задача из батча. Если None, берём первую
        (совместимость со старым single-task ingest'ом).
        """
        det = detection if detection is not None else (
            outcome.detections[0] if outcome.detections else None
        )
        if det is None or not det.is_task:
            return None

        resolution = await resolve_assignee(
            session=self._session,
            chat_db_id=outcome.chat.id,
            author=outcome.sender,
            detection=det,
        )

        from app.application.ai_memory import topic_signature_from
        signature = det.topic_signature or topic_signature_from(det.task_summary or outcome.message.text)

        task = await self._tasks.create(
            chat_id=outcome.chat.id,
            source_message_id=outcome.message.id,
            author_user_id=outcome.sender.id,
            assignee_user_id=resolution.user.id if resolution.user else None,
            title=_safe_title(det.task_summary, outcome.message.text),
            description=det.task_description or outcome.message.text,
            priority=det.priority,
            deadline_at=_normalize_deadline(det.deadline_at),
            detection_confidence=det.confidence,
            created_via="ai_auto",
            topic_signature=signature,
        )
        await self._state.record_created(task=task, actor_user_id=outcome.sender.id)

        # ── Self-task ────────────────────────────────────────────────────
        if resolution.reason == "self":
            await self._state.mark_sent(task_id=task.id, actor_user_id=None)
            await self._state.accept(task_id=task.id, actor_user_id=outcome.sender.id)
            log.info("dispatch.self_task", task_id=task.id)
            return DispatchOutcome(task=task, assignee=resolution.user, dm_delivered=True, reason="self")

        # ── Нужен picker ─────────────────────────────────────────────────
        if resolution.user is None:
            candidates = await self._candidates_for_picker(
                chat_db_id=outcome.chat.id,
                author=outcome.sender,
                prefer=resolution.candidates,
            )
            await upsert_card(
                bot=self._bot,
                task=task,
                user=outcome.sender,
                role="author",
                text=render_author_pick_assignee(task),
                markup=build_assignee_picker(task.id, candidates),
                notify=True,
            )
            return DispatchOutcome(
                task=task, assignee=None, dm_delivered=False, reason="picker_shown",
            )

        # ── Исполнитель найден — DM-карточка ему ─────────────────────────
        exec_id = await upsert_card(
            bot=self._bot,
            task=task,
            user=resolution.user,
            role="executor",
            text=render_executor_card_sent(task, outcome.sender),
            markup=build_executor_card_sent(task.id),
            notify=True,
        )
        dm_ok = exec_id is not None

        if dm_ok:
            await self._state.mark_sent(task_id=task.id, actor_user_id=None)
        else:
            await self._state.record_dispatch_failed(
                task_id=task.id, actor_user_id=None, reason="dm_blocked",
            )
            # UC-4.3 — публикуем chat-card с deep-link'ом в ЛС бота.
            me = await self._bot.me()
            await upsert_group_card(
                bot=self._bot,
                task=task,
                chat=outcome.chat,
                text=render_group_phase_b(task, outcome.sender, resolution.user),
                markup=build_group_phase_b(task.id, me.username or ""),
            )

        # Рефреш живой карточки автору — под актуальный статус.
        await upsert_card(
            bot=self._bot,
            task=task,
            user=outcome.sender,
            role="author",
            text=render_author_live_card(task, resolution.user),
            markup=build_author_card_for_status(task.status, task.id),
            notify=True,
        )

        return DispatchOutcome(
            task=task, assignee=resolution.user, dm_delivered=dm_ok,
            reason="sent" if dm_ok else "dm_blocked",
        )

    # ── helpers ──────────────────────────────────────────────────────────
    async def _candidates_for_picker(
        self, *, chat_db_id: int, author: User, prefer: list[User],
    ) -> list[User]:
        ids = {u.id for u in prefer}
        result: list[User] = list(prefer)
        for uid in await self._members.list_for_chat(chat_db_id):
            if uid == author.id or uid in ids:
                continue
            user = await self._users.get(uid)
            if user is None:
                continue
            ids.add(uid)
            result.append(user)
        return result


def _safe_title(summary: str | None, fallback: str | None) -> str:
    raw = (summary or fallback or "Задача").strip()
    return raw[:512]


def _normalize_deadline(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=None) if dt.tzinfo is not None else dt
