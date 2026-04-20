"""Alembic применяется с нуля и все таблицы из SPEC §8 реально созданы."""
from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect

from app import paths as paths_module
from app.infrastructure.db.alembic_runner import upgrade_to_head


EXPECTED_TABLES = {
    "users",
    "chats",
    "chat_memberships",
    "chat_settings",
    "messages",
    "tasks",
    "task_observers",
    "task_events",
    "ai_decision_logs",
    "auth_escalations",
    "clarification_sessions",
    "sent_reminders",
    "user_signals",
    "bot_state",
    "fsm_state",
}


def test_migrations_produce_expected_tables(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "bot.db"
    monkeypatch.setattr(paths_module, "DB_PATH", db_file)
    monkeypatch.setattr("app.infrastructure.db.engine.DB_PATH", db_file, raising=False)

    upgrade_to_head()

    inspector = inspect(create_engine(f"sqlite:///{db_file.as_posix()}"))
    existing = set(inspector.get_table_names())
    missing = EXPECTED_TABLES - existing
    assert not missing, f"Миграция не создала таблицы: {missing}"
