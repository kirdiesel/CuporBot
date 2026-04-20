"""Assemble the aiogram Dispatcher with middleware and handlers."""
from __future__ import annotations

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.bot.fsm import SqlAlchemyStorage
from app.bot.handlers import root_router
from app.bot.middleware import (
    ActorMiddleware,
    DetectorMiddleware,
    ErrorMiddleware,
    LoggingContextMiddleware,
    SessionMiddleware,
)
from app.infrastructure.ai import TaskDetector


def build_bot(bot_token: str) -> Bot:
    return Bot(
        token=bot_token,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )


def build_dispatcher(
    session_factory: async_sessionmaker,
    detector: TaskDetector,
) -> Dispatcher:
    dp = Dispatcher(storage=SqlAlchemyStorage(session_factory))

    #   logging_ctx → session → actor → detector → errors → handler
    dp.update.outer_middleware(LoggingContextMiddleware())
    dp.update.outer_middleware(SessionMiddleware(session_factory))
    dp.update.outer_middleware(ActorMiddleware())
    dp.update.outer_middleware(DetectorMiddleware(detector))
    dp.update.outer_middleware(ErrorMiddleware())

    dp.include_router(root_router)
    return dp
