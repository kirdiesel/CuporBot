"""Dead-simple dependency container.

Sprint 0 scope — holds long-lived singletons. When we add use-cases, each
gets a factory method here that receives a session and returns a fresh
use-case instance bound to that session.
"""
from __future__ import annotations

from dataclasses import dataclass

from aiogram import Bot, Dispatcher
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

from app.config import Settings


@dataclass
class Container:
    settings: Settings
    engine: AsyncEngine
    session_factory: async_sessionmaker
    bot: Bot
    dispatcher: Dispatcher
    scheduler: AsyncIOScheduler
