"""Aggregate handler routers."""
from aiogram import Router

from app.bot.handlers import (
    ambiguity,
    assignee_pick,
    author_review,
    author_task,
    chat_lifecycle,
    chat_settings,
    clarification,
    delegation,
    diagnostics,
    group_card,
    group_ingest,
    menu,
    start,
    task_card,
)

root_router = Router(name="root")
root_router.include_router(start.router)
root_router.include_router(diagnostics.router)
root_router.include_router(menu.router)
root_router.include_router(task_card.router)
root_router.include_router(author_task.router)
root_router.include_router(assignee_pick.router)
root_router.include_router(author_review.router)
root_router.include_router(ambiguity.router)
root_router.include_router(clarification.router)
root_router.include_router(delegation.router)
root_router.include_router(chat_settings.router)
root_router.include_router(group_card.router)
root_router.include_router(chat_lifecycle.router)
root_router.include_router(group_ingest.router)

__all__ = ["root_router"]
