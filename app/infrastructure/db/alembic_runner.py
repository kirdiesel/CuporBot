"""Programmatic Alembic migration runner — вызывается на старте бота и в тестах."""
from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config

from app.paths import PROJECT_ROOT


def _build_config() -> Config:
    ini_path = PROJECT_ROOT / "alembic.ini"
    cfg = Config(str(ini_path))
    # script_location may be relative to the INI; alembic resolves it, but we
    # pin it explicitly to avoid cwd surprises when running from EXE.
    cfg.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    return cfg


def upgrade_to_head() -> None:
    """Apply all pending migrations. Safe to call multiple times."""
    command.upgrade(_build_config(), "head")


def current_revision() -> str | None:
    cfg = _build_config()
    try:
        from alembic.script import ScriptDirectory
        from alembic.runtime.migration import MigrationContext
        from sqlalchemy import create_engine

        engine = create_engine(cfg.get_main_option("sqlalchemy.url") or "sqlite:///:memory:")
        with engine.connect() as conn:
            return MigrationContext.configure(conn).get_current_revision()
    except Exception:
        return None


__all__ = ["upgrade_to_head", "current_revision", "Path"]
