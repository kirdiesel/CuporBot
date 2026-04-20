"""Резолвер исполнителя.

Стратегия (Sprint 1, Итер 3b):
    1. self_assignment → автор = исполнитель.
    2. Точное совпадение @username среди участников чата.
    3. Совпадение по full_name: сравниваем токены (слова длиной ≥3 символа
       без регистра) между кандидатом и участниками чата.
       Побеждает кандидат с >1 совпадающим токеном, если он единственный такой;
       если >1 участника совпали или совпал только 1 токен на одного —
       считаем ambiguous и ничего не выбираем (UC-3B отправит picker).
    4. Ничего из указанного → no_assignee / not_in_chat.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.ai import DetectionResult
from app.infrastructure.db.models import ChatMembership, User


_WORD = re.compile(r"[A-Za-zА-Яа-яЁё]{3,}")


def _tokens(text: str | None) -> set[str]:
    if not text:
        return set()
    return {m.group(0).lower() for m in _WORD.finditer(text)}


@dataclass(slots=True)
class AssigneeResolution:
    user: User | None
    reason: str     # "single" | "self" | "ambiguous" | "no_assignee" | "not_in_chat"
    candidates: list[User]    # для UC-3B — кандидаты для picker'а


async def _chat_members(session: AsyncSession, chat_db_id: int) -> list[User]:
    stmt = (
        select(User)
        .join(ChatMembership, ChatMembership.user_id == User.id)
        .where(ChatMembership.chat_id == chat_db_id)
    )
    return list((await session.execute(stmt)).scalars().all())


def _match_username(candidate_username: str, members: list[User]) -> User | None:
    norm = candidate_username.lstrip("@").lower()
    for u in members:
        if u.username and u.username.lower() == norm:
            return u
    return None


def _match_full_name(candidate_full_name: str, members: list[User], *, exclude: User) -> list[User]:
    want = _tokens(candidate_full_name)
    if not want:
        return []
    hits: list[tuple[int, User]] = []
    for u in members:
        if u.id == exclude.id:
            continue
        have = _tokens(u.full_name)
        if u.username:
            have.add(u.username.lower())
        overlap = len(want & have)
        if overlap >= 2:
            hits.append((overlap, u))
    # Лучшие совпадения первыми
    hits.sort(key=lambda x: x[0], reverse=True)
    return [u for _, u in hits]


async def resolve_assignee(
    *,
    session: AsyncSession,
    chat_db_id: int,
    author: User,
    detection: DetectionResult,
) -> AssigneeResolution:
    if detection.self_assignment:
        return AssigneeResolution(user=author, reason="self", candidates=[author])

    if not detection.assignee_candidates:
        return AssigneeResolution(user=None, reason="no_assignee", candidates=[])

    members = await _chat_members(session, chat_db_id)

    for cand in detection.assignee_candidates:
        if cand.username:
            user = _match_username(cand.username, members)
            if user is not None:
                return AssigneeResolution(user=user, reason="single", candidates=[user])

    # full_name fallback — по каждому кандидату ищем в участниках
    name_hits_union: list[User] = []
    seen_ids: set[int] = set()
    for cand in detection.assignee_candidates:
        if not cand.full_name:
            continue
        for u in _match_full_name(cand.full_name, members, exclude=author):
            if u.id in seen_ids:
                continue
            seen_ids.add(u.id)
            name_hits_union.append(u)

    if len(name_hits_union) == 1:
        return AssigneeResolution(user=name_hits_union[0], reason="single", candidates=name_hits_union)
    if len(name_hits_union) > 1:
        return AssigneeResolution(user=None, reason="ambiguous", candidates=name_hits_union)

    # @username был, но среди участников не нашёлся.
    return AssigneeResolution(user=None, reason="not_in_chat", candidates=[])
