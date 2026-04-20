"""IngestService — идемпотентный приём сообщения из группового чата.

v2:
- детектор возвращает DetectionBatch (0..N задач);
- собирается context_window (последние 3 сообщения чата за 3 минуты);
- reply-suppression применяется ко всему батчу.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai import (
    ContextMessage,
    DetectionBatch,
    DetectionRequest,
    DetectionResult,
    TaskDetector,
    UserCandidate,
)
from app.infrastructure.db.models import Chat, Message, User
from app.infrastructure.db.repositories import (
    AIDecisionLogRepository,
    ChatMembershipRepository,
    ChatRepository,
    MessageRepository,
    TaskRepository,
    UserRepository,
)

log = structlog.get_logger(__name__)


@dataclass(slots=True)
class IngestOutcome:
    chat: Chat
    sender: User
    message: Message
    detections: list[DetectionResult] = field(default_factory=list)
    created: bool = False            # первое ли это появление сообщения в ingest
    rationale: str | None = None     # общий комментарий детектора

    @property
    def detection(self) -> DetectionResult | None:
        return self.detections[0] if self.detections else None


class IngestService:
    def __init__(self, session: AsyncSession, detector: TaskDetector) -> None:
        self._session = session
        self._detector = detector
        self._users = UserRepository(session)
        self._chats = ChatRepository(session)
        self._members = ChatMembershipRepository(session)
        self._messages = MessageRepository(session)
        self._ai_logs = AIDecisionLogRepository(session)
        self._tasks = TaskRepository(session)

    async def handle_group_message(
        self,
        *,
        telegram_chat_id: int,
        chat_title: str | None,
        telegram_message_id: int,
        sender_telegram_user_id: int,
        sender_username: str | None,
        sender_full_name: str | None,
        text: str | None,
        reply_text: str | None,
        reply_to_message_id: int | None,
        reply_author_username: str | None = None,
        reply_author_full_name: str | None = None,
        raw_payload: dict[str, Any] | None = None,
    ) -> IngestOutcome | None:
        if not text:
            return None

        chat = await self._chats.upsert(
            telegram_chat_id=telegram_chat_id,
            title=chat_title,
        )
        if not chat.is_tracked:
            return None

        sender = await self._users.upsert(
            telegram_user_id=sender_telegram_user_id,
            username=sender_username,
            full_name=sender_full_name,
        )
        await self._members.ensure(chat.id, sender.id)

        message, created = await self._messages.get_or_create(
            chat_id=chat.id,
            telegram_message_id=telegram_message_id,
            sender_user_id=sender.id,
            reply_to_message_id=reply_to_message_id,
            text=text,
            raw_payload=raw_payload,
        )

        if not created:
            log.info("ingest.duplicate", chat_id=chat.id, tg_msg_id=telegram_message_id)
            return IngestOutcome(
                chat=chat, sender=sender, message=message,
                detections=[], created=False, rationale="duplicate",
            )

        participants = await self._members.list_for_chat(chat.id)
        known = await self._collect_participants(participants)

        # Контекстное окно (SPEC §6.5/Функция Б): последние 3 сообщения чата
        # за 3 минуты — пригодится AI для вытаскивания автора/исполнителя
        # из предыдущей реплики.
        ctx_rows = await self._messages.recent_for_context(
            chat_id=chat.id, before_message_id=message.id,
        )
        context_window = await self._build_context_window(ctx_rows)

        try:
            now_local = datetime.now(ZoneInfo(chat.timezone))
        except Exception:
            now_local = datetime.now()

        batch = await self._detector.detect(
            DetectionRequest(
                chat_id=chat.id,
                message_id=message.id,
                author_username=sender.username,
                author_full_name=sender.full_name,
                text=text,
                reply_text=reply_text,
                reply_author_username=reply_author_username,
                reply_author_full_name=reply_author_full_name,
                known_participants=known,
                soft_signals=[],   # AI-память — Sprint 4
                context_window=context_window,
                chat_timezone=chat.timezone,
                now_in_chat_tz=now_local,
            )
        )

        # Reply anti-dup: если current message — reply на сообщение-источник
        # уже созданной задачи, «гасим» весь батч.
        if batch.tasks and reply_to_message_id is not None:
            parent = await self._messages.get_by_telegram_ref(
                chat_id=chat.id, telegram_message_id=reply_to_message_id,
            )
            if parent is not None:
                related = await self._tasks.find_by_source_message(parent.id)
                if related is not None:
                    log.info(
                        "ingest.reply_suppressed",
                        related_task_id=related.id,
                        chat_id=chat.id,
                        tg_msg_id=telegram_message_id,
                    )
                    batch = DetectionBatch(
                        tasks=[],
                        rationale_short=f"reply_to_task_{related.id}",
                    )

        # Функция Б: если AI вытащил исполнителя/автора из контекста
        # (context_source_message_ids непустой), снижаем confidence до 0.80.
        # Это гарантирует, что такая задача проходит через ambiguity-prompt —
        # автор явно подтверждает перед созданием. Защита от галлюцинаций.
        for t in batch.tasks:
            if t.context_source_message_ids and t.confidence > 0.80:
                log.info(
                    "ingest.context_derived_capped",
                    from_confidence=t.confidence,
                    to_confidence=0.80,
                    context_ids=t.context_source_message_ids,
                )
                t.confidence = 0.80

        # AI-лог: всегда пишем результат (даже пустой) — для аудита и метрик.
        await self._ai_logs.append(
            chat_id=chat.id,
            message_id=message.id,
            related_task_id=None,
            decision_type="task_detection",
            confidence=(batch.tasks[0].confidence if batch.tasks else None),
            prompt_version=self._detector.prompt_version,
            model_name=self._detector.model_name,
            input_snapshot={"text": text, "reply_text": reply_text},
            output_snapshot=batch.model_dump(mode="json"),
        )

        log.info(
            "ingest.detected",
            chat_id=chat.id,
            tg_msg_id=telegram_message_id,
            count=len(batch.tasks),
            rationale=batch.rationale_short,
        )

        return IngestOutcome(
            chat=chat,
            sender=sender,
            message=message,
            detections=list(batch.tasks),
            created=True,
            rationale=batch.rationale_short,
        )

    async def _collect_participants(self, user_ids: list[int]) -> list[UserCandidate]:
        result: list[UserCandidate] = []
        for uid in user_ids:
            user = await self._users.get(uid)
            if user is None:
                continue
            result.append(UserCandidate(username=user.username, full_name=user.full_name))
        return result

    async def _build_context_window(self, msgs: list[Message]) -> list[ContextMessage]:
        if not msgs:
            return []
        now = datetime.now()
        out: list[ContextMessage] = []
        for m in msgs:
            author_u: str | None = None
            author_n: str | None = None
            if m.sender_user_id is not None:
                u = await self._users.get(m.sender_user_id)
                if u is not None:
                    author_u = u.username
                    author_n = u.full_name
            minutes = max(0, int((now - m.created_at).total_seconds() // 60))
            out.append(ContextMessage(
                telegram_message_id=m.telegram_message_id,
                author_username=author_u,
                author_full_name=author_n,
                text=m.text or "",
                minutes_ago=minutes,
            ))
        return out
