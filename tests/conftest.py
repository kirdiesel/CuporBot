"""Общие фикстуры для тестов.

Sprint 0 — минимум: временная SQLite-база с применёнными миграциями + session.
В Sprint 1 добавляются bot_mock, actor_factory, task_factory, freezegun clock.
"""
from __future__ import annotations

import tempfile
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db import create_engine, create_session_factory
from app.infrastructure.db.models import Base


@pytest.fixture
def tmp_db_path() -> Path:
    """Временный sqlite-файл на тест."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as fh:
        return Path(fh.name)


@pytest_asyncio.fixture
async def db_session(tmp_db_path: Path) -> AsyncGenerator[AsyncSession, None]:
    """Engine + миграции + одна сессия. Tables created via `Base.metadata.create_all`
    — быстрее, чем alembic для модульных тестов. Alembic проверяется отдельным
    тестом в tests/integration/.
    """
    engine = create_engine(tmp_db_path)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = create_session_factory(engine)
    async with factory() as session:
        yield session
    await engine.dispose()
    tmp_db_path.unlink(missing_ok=True)
