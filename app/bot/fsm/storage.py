"""aiogram FSM storage backed by the same SQLite database.

Persists FSM context across restarts — users never lose a multi-step input
(see SPEC §5.5, §5.6).
"""
from __future__ import annotations

from typing import Any

from aiogram.fsm.state import State
from aiogram.fsm.storage.base import BaseStorage, StateType, StorageKey
from sqlalchemy import delete, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.infrastructure.db.models import FsmState


def _encode_key(key: StorageKey) -> str:
    """Stable string representation for the composite key."""
    return f"{key.bot_id}:{key.chat_id}:{key.user_id}:{key.destiny}"


class SqlAlchemyStorage(BaseStorage):
    def __init__(self, session_factory: async_sessionmaker) -> None:
        super().__init__()
        self._session_factory = session_factory

    async def set_state(self, key: StorageKey, state: StateType = None) -> None:
        encoded = _encode_key(key)
        value: str | None
        if state is None:
            value = None
        elif isinstance(state, State):
            value = state.state
        else:
            value = str(state)

        async with self._session_factory() as session:
            stmt = (
                sqlite_insert(FsmState)
                .values(key=encoded, state=value)
                .on_conflict_do_update(
                    index_elements=[FsmState.key],
                    set_={"state": value},
                )
            )
            await session.execute(stmt)
            await session.commit()

    async def get_state(self, key: StorageKey) -> str | None:
        encoded = _encode_key(key)
        async with self._session_factory() as session:
            row = await session.execute(select(FsmState.state).where(FsmState.key == encoded))
            return row.scalar_one_or_none()

    async def set_data(self, key: StorageKey, data: dict[str, Any]) -> None:
        encoded = _encode_key(key)
        async with self._session_factory() as session:
            stmt = (
                sqlite_insert(FsmState)
                .values(key=encoded, data=data)
                .on_conflict_do_update(
                    index_elements=[FsmState.key],
                    set_={"data": data},
                )
            )
            await session.execute(stmt)
            await session.commit()

    async def get_data(self, key: StorageKey) -> dict[str, Any]:
        encoded = _encode_key(key)
        async with self._session_factory() as session:
            row = await session.execute(select(FsmState.data).where(FsmState.key == encoded))
            value = row.scalar_one_or_none()
            return dict(value) if isinstance(value, dict) else {}

    async def close(self) -> None:
        # Session factory is owned by the container; nothing to close here.
        return None

    async def clear(self, key: StorageKey) -> None:
        encoded = _encode_key(key)
        async with self._session_factory() as session:
            await session.execute(delete(FsmState).where(FsmState.key == encoded))
            await session.commit()
