"""User signals — AI soft-preference memory."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import UserSignal


class UserSignalRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def bump(
        self, *, chat_id: int, user_id: int, topic_signature: str, delta: float = 1.0,
    ) -> None:
        stmt = (
            sqlite_insert(UserSignal)
            .values(
                chat_id=chat_id, user_id=user_id,
                topic_signature=topic_signature, weight=delta,
                updated_at=datetime.now(),
            )
            .on_conflict_do_update(
                index_elements=[UserSignal.chat_id, UserSignal.user_id, UserSignal.topic_signature],
                set_={"weight": UserSignal.weight + delta, "updated_at": datetime.now()},
            )
        )
        await self._session.execute(stmt)

    async def top_for_topic(
        self, *, chat_id: int, topic_signature: str, limit: int = 3,
    ) -> list[tuple[int, float]]:
        stmt = (
            select(UserSignal.user_id, UserSignal.weight)
            .where(
                UserSignal.chat_id == chat_id,
                UserSignal.topic_signature == topic_signature,
            )
            .order_by(UserSignal.weight.desc())
            .limit(limit)
        )
        return [(uid, w) for uid, w in (await self._session.execute(stmt)).all()]
