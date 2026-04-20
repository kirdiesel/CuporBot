"""IngestService — идемпотентность, AI-лог, сохранение сообщений."""
from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ingest import IngestService
from app.infrastructure.ai import StubTaskDetector
from app.infrastructure.db.models import AIDecisionLog, Message


@pytest.mark.asyncio
async def test_ingest_creates_user_chat_message_log(db_session: AsyncSession) -> None:
    ingest = IngestService(db_session, StubTaskDetector())

    outcome = await ingest.handle_group_message(
        telegram_chat_id=-10099,
        chat_title="Test chat",
        telegram_message_id=42,
        sender_telegram_user_id=12345,
        sender_username="viktor",
        sender_full_name="Виктор",
        text="@ivan, подготовь отчёт до пятницы",
        reply_text=None,
        reply_to_message_id=None,
        raw_payload=None,
    )

    assert outcome is not None
    assert outcome.created
    assert outcome.detection.is_task
    assert outcome.detection.confidence >= 0.85

    # Лог AI сохранён
    logs = (await db_session.execute(select(AIDecisionLog))).scalars().all()
    assert len(logs) == 1
    assert logs[0].decision_type == "task_detection"
    assert logs[0].confidence >= 0.85


@pytest.mark.asyncio
async def test_ingest_is_idempotent(db_session: AsyncSession) -> None:
    ingest = IngestService(db_session, StubTaskDetector())
    kwargs = dict(
        telegram_chat_id=-10099,
        chat_title="T",
        telegram_message_id=7,
        sender_telegram_user_id=1,
        sender_username="u",
        sender_full_name=None,
        text="@ivan сделай отчёт",
        reply_text=None,
        reply_to_message_id=None,
        raw_payload=None,
    )
    first = await ingest.handle_group_message(**kwargs)
    second = await ingest.handle_group_message(**kwargs)

    assert first and second
    assert first.created is True
    assert second.created is False
    # Одна запись в messages, один лог
    msgs = (await db_session.execute(select(Message))).scalars().all()
    logs = (await db_session.execute(select(AIDecisionLog))).scalars().all()
    assert len(msgs) == 1
    assert len(logs) == 1


@pytest.mark.asyncio
async def test_empty_text_is_ignored(db_session: AsyncSession) -> None:
    ingest = IngestService(db_session, StubTaskDetector())
    outcome = await ingest.handle_group_message(
        telegram_chat_id=-10099,
        chat_title=None,
        telegram_message_id=1,
        sender_telegram_user_id=1,
        sender_username=None,
        sender_full_name=None,
        text=None,
        reply_text=None,
        reply_to_message_id=None,
        raw_payload=None,
    )
    assert outcome is None
