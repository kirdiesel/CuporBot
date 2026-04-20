"""StubTaskDetector — базовое покрытие правил."""
from __future__ import annotations

from datetime import datetime

import pytest

from app.infrastructure.ai import DetectionRequest, StubTaskDetector


def _req(text: str, *, reply_text: str | None = None, author: str = "viktor") -> DetectionRequest:
    return DetectionRequest(
        chat_id=1,
        message_id=1,
        author_username=author,
        author_full_name="Test",
        text=text,
        reply_text=reply_text,
        now_in_chat_tz=datetime(2026, 4, 17, 12, 0),
    )


@pytest.mark.asyncio
async def test_imperative_detected() -> None:
    result = await StubTaskDetector().detect(_req("@ivan, подготовь отчёт до пятницы"))
    assert result.is_task
    assert result.confidence >= 0.85
    assert any(c.username == "ivan" for c in result.assignee_candidates)


@pytest.mark.asyncio
async def test_ack_rejected() -> None:
    result = await StubTaskDetector().detect(_req("ок, договорились"))
    assert not result.is_task


@pytest.mark.asyncio
async def test_self_assignment() -> None:
    result = await StubTaskDetector().detect(_req("нужно собрать данные, я займусь сам"))
    # Мы возвращаем self_future → не задача; self_assignment флаг не обязателен в Stub
    assert not result.is_task


@pytest.mark.asyncio
async def test_need_without_mention_is_medium() -> None:
    result = await StubTaskDetector().detect(_req("нужно проверить документ от юриста"))
    assert result.is_task
    assert 0.5 <= result.confidence < 0.85


@pytest.mark.asyncio
async def test_empty_text_ignored() -> None:
    result = await StubTaskDetector().detect(_req("  "))
    assert not result.is_task
    assert result.confidence < 0.1
