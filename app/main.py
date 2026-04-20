"""Entry point: `python -m app.main` or packaged `run.exe`.

Lifecycle:
    1. Ensure `data/` dirs and logs.
    2. Load config (or launch wizard if absent).
    3. Apply Alembic migrations.
    4. Build container, Dispatcher, scheduler.
    5. Start tray icon.
    6. Run polling.
    7. On SIGINT / "Выход" — graceful shutdown.
"""
from __future__ import annotations

import asyncio
import signal
import sys
from datetime import datetime

import structlog

from app.application.reminders import sweep_once
from app.bot.bootstrap import build_bot, build_dispatcher
from app.config import Settings, load_from_ini
from app.container import Container
from app.infrastructure.ai import build_detector
from app.infrastructure.db import create_engine, create_session_factory
from app.infrastructure.db.alembic_runner import upgrade_to_head
from app.infrastructure.scheduler.engine import create_scheduler
from app.infrastructure.tray import TrayApp
from app.logging import configure_logging, get_logger
from app.paths import CONFIG_PATH, ensure_data_dirs
from app.ui_setup import run_first_run_wizard


log: structlog.stdlib.BoundLogger


def _ensure_settings() -> Settings:
    """Load config; run wizard if missing or invalid."""
    if not CONFIG_PATH.exists():
        _say_startup("config.ini не найден — открываю мастер настройки…")
        settings = run_first_run_wizard()
        if settings is None:
            _say_startup("Мастер отменён. Завершение.")
            sys.exit(0)
        return settings

    try:
        return load_from_ini(CONFIG_PATH)
    except Exception as exc:  # invalid config
        _say_startup(f"Ошибка чтения config.ini: {exc}. Открываю мастер…")
        settings = run_first_run_wizard()
        if settings is None:
            sys.exit(1)
        return settings


def _say_startup(msg: str) -> None:
    """Стандартный вывод до того, как настроен structlog."""
    print(f"[Ассистент поручений] {msg}", flush=True)


def _build_container(settings: Settings) -> Container:
    engine = create_engine()
    session_factory = create_session_factory(engine)
    detector = build_detector(settings)
    bot = build_bot(settings.telegram.bot_token)
    dispatcher = build_dispatcher(session_factory, detector)
    scheduler = create_scheduler()
    return Container(
        settings=settings,
        engine=engine,
        session_factory=session_factory,
        bot=bot,
        dispatcher=dispatcher,
        scheduler=scheduler,
    )


async def _run_polling(container: Container, stop_event: asyncio.Event) -> None:
    # Регистрируем sweep-задачу напоминаний (SPEC §7): раз в 60 сек.
    container.scheduler.add_job(
        sweep_once,
        trigger="interval",
        seconds=60,
        id="reminders.sweep",
        replace_existing=True,
        args=[container.session_factory, container.bot],
        max_instances=1,
        coalesce=True,
        misfire_grace_time=300,
    )
    container.scheduler.start()
    log.info("scheduler.started")

    polling_task = asyncio.create_task(
        container.dispatcher.start_polling(
            container.bot,
            allowed_updates=container.dispatcher.resolve_used_update_types(),
            handle_signals=False,
        ),
        name="polling",
    )
    log.info("polling.started")

    try:
        await stop_event.wait()
    finally:
        log.info("shutdown.initiated")
        await container.dispatcher.stop_polling()
        polling_task.cancel()
        try:
            await polling_task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass
        container.scheduler.shutdown(wait=True)
        await container.bot.session.close()
        await container.engine.dispose()
        log.info("shutdown.done", at=datetime.now().isoformat())


async def _amain(settings: Settings) -> int:
    log.info("app.boot", version="3.0.0.dev0")

    container = _build_container(settings)

    stop_event = asyncio.Event()
    loop = asyncio.get_running_loop()

    def _request_stop() -> None:
        if not stop_event.is_set():
            log.info("stop.requested")
            loop.call_soon_threadsafe(stop_event.set)

    # SIGINT / SIGTERM — graceful stop
    try:
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, _request_stop)
    except (NotImplementedError, RuntimeError):
        # add_signal_handler недоступен на Windows для SIGTERM
        pass

    # Tray-иконка умеет только остановить цикл
    tray = TrayApp(on_quit=_request_stop)
    tray.set_status(running=True)
    tray.run()

    try:
        await _run_polling(container, stop_event)
    finally:
        tray.stop()

    return 0


def main() -> None:
    # Pre-async bootstrap: dirs, config, logging, migrations.
    # Must run OUTSIDE the event loop — alembic's env.py starts its own
    # asyncio.run() and can't nest into an existing loop.
    ensure_data_dirs()
    settings = _ensure_settings()
    configure_logging(settings)

    global log
    log = get_logger("app.main")

    _say_startup("Применяю миграции БД…")
    upgrade_to_head()
    log.info("alembic.upgrade_head")

    try:
        sys.exit(asyncio.run(_amain(settings)))
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
