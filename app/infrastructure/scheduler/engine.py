"""APScheduler scheduler.

В Sprint 2–4 у нас только sweep-job (идемпотентный, раз в 60 сек), поэтому
persistent-хранилище не нужно — MemoryJobStore по умолчанию. При рестарте
main.py перерегистрирует job, следующий тик догонит состояние (sent_reminders
блокирует двойную отправку).

При добавлении scheduled per-task jobs (которых у нас нет — используем sweep)
можно будет подключить SQLAlchemyJobStore, но тогда callable и args должны
быть пикляемыми (module-level function + примитивы).
"""
from __future__ import annotations

from apscheduler.schedulers.asyncio import AsyncIOScheduler


def create_scheduler() -> AsyncIOScheduler:
    return AsyncIOScheduler()
