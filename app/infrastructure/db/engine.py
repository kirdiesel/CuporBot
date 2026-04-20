"""SQLite + WAL engine.

Single-writer process on Windows; WAL mode allows non-blocking readers and
faster writes than default journal mode. `synchronous=NORMAL` is safe enough
for personal/team-size deployments and gives a nice throughput boost.
"""
from __future__ import annotations

from pathlib import Path

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.paths import DB_PATH


def _sqlite_url(path: Path) -> str:
    # sqlite+aiosqlite:////absolute/path OR sqlite+aiosqlite:///relative
    return f"sqlite+aiosqlite:///{path.as_posix()}"


def create_engine(db_path: Path = DB_PATH, *, echo: bool = False) -> AsyncEngine:
    """Create an AsyncEngine pointing to the given SQLite file.

    Applies WAL-friendly pragmas on every new sqlite3 connection.
    """
    db_path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_async_engine(
        _sqlite_url(db_path),
        echo=echo,
        future=True,
        connect_args={"timeout": 30},
    )
    apply_sqlite_pragmas(engine)
    return engine


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


def apply_sqlite_pragmas(engine: AsyncEngine) -> None:
    """Register a connection event that enables WAL and other pragmas.

    Using sync `event.listens_for` on the sync wrapper — pragmas run synchronously
    on the raw DBAPI connection when aiosqlite checks it out.
    """

    @event.listens_for(engine.sync_engine, "connect")
    def _set_pragmas(dbapi_connection, _connection_record):  # type: ignore[no-untyped-def]
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=30000")
        finally:
            cursor.close()
