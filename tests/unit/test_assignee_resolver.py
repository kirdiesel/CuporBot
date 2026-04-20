"""Резолвер исполнителя."""
from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.tasks.resolver import resolve_assignee
from app.infrastructure.ai import DetectionResult, UserCandidate
from app.infrastructure.db.models import Chat, ChatMembership, User


async def _seed(db_session: AsyncSession) -> tuple[Chat, User, User]:
    chat = Chat(telegram_chat_id=-1, title="t")
    author = User(telegram_user_id=10, username="viktor", full_name="Виктор")
    ivan = User(telegram_user_id=20, username="ivan", full_name="Иван")
    db_session.add_all([chat, author, ivan])
    await db_session.flush()
    db_session.add_all([
        ChatMembership(chat_id=chat.id, user_id=author.id),
        ChatMembership(chat_id=chat.id, user_id=ivan.id),
    ])
    await db_session.flush()
    return chat, author, ivan


@pytest.mark.asyncio
async def test_single_mention(db_session: AsyncSession) -> None:
    chat, author, ivan = await _seed(db_session)
    det = DetectionResult(
        is_task=True,
        confidence=0.9,
        assignee_candidates=[UserCandidate(username="ivan")],
    )
    r = await resolve_assignee(session=db_session, chat_db_id=chat.id, author=author, detection=det)
    assert r.reason == "single"
    assert r.user is not None and r.user.id == ivan.id


@pytest.mark.asyncio
async def test_self_assignment(db_session: AsyncSession) -> None:
    chat, author, _ = await _seed(db_session)
    det = DetectionResult(is_task=True, confidence=0.9, self_assignment=True)
    r = await resolve_assignee(session=db_session, chat_db_id=chat.id, author=author, detection=det)
    assert r.reason == "self"
    assert r.user == author


@pytest.mark.asyncio
async def test_not_in_chat(db_session: AsyncSession) -> None:
    chat, author, _ = await _seed(db_session)
    det = DetectionResult(
        is_task=True,
        confidence=0.9,
        assignee_candidates=[UserCandidate(username="stranger")],
    )
    r = await resolve_assignee(session=db_session, chat_db_id=chat.id, author=author, detection=det)
    assert r.reason == "not_in_chat"
    assert r.user is None


@pytest.mark.asyncio
async def test_no_mentions(db_session: AsyncSession) -> None:
    chat, author, _ = await _seed(db_session)
    det = DetectionResult(is_task=True, confidence=0.7)
    r = await resolve_assignee(session=db_session, chat_db_id=chat.id, author=author, detection=det)
    assert r.reason == "no_assignee"
