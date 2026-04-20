"""Главное меню в ЛС — одно «живое» inline-сообщение, которое перерисовывается.

Разделы:
    - menu      → корневое меню
    - tasks     → все задачи пользователя (автор и исполнитель вместе)
    - settings  → настройки (список чатов)
    - help      → помощь

Клик по задаче (TaskCallback action=open) открывает read-only карточку
задачи в том же сообщении меню. Действия (accept/submit/close) делаются
на живой DM-карточке, не здесь — чтобы не дублировать UI.
"""
from __future__ import annotations

from contextlib import suppress

import structlog
from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callback_data import HomeCallback, TaskCallback
from app.bot.keyboards.chat_settings import build_chat_list
from app.bot.keyboards.main_menu import build_back_to_menu, build_home_inline
from app.bot.keyboards.task_list import build_task_list, build_task_view_navigation
from app.bot.texts.menu import render_help, render_home
from app.bot.texts.settings import render_chat_list
from app.bot.texts.task_list import (
    render_task_readonly_view,
    render_tasks_list,
)
from app.infrastructure.db.models import User
from app.infrastructure.db.repositories import ChatRepository, TaskRepository, UserRepository


log = structlog.get_logger(__name__)
router = Router(name="menu")


@router.callback_query(HomeCallback.filter())
async def on_home_callback(
    callback: CallbackQuery,
    callback_data: HomeCallback,
    session: AsyncSession,
    actor: User,
) -> None:
    if callback.message is None or getattr(callback.message, "chat", None) is None:
        await callback.answer()
        return
    if callback.message.chat.type != "private":
        await callback.answer()
        return

    action = callback_data.action

    if action == "menu":
        await _render(callback, render_home(), build_home_inline())
    elif action in {"tasks", "orders"}:
        # «orders» оставлен как алиас на случай старых кнопок — в UI раздел
        # один, все задачи пользователя (любая роль) в одном списке.
        tasks = await TaskRepository(session).list_for_user_any_role(actor.id)
        markup = build_task_list(tasks, my_user_id=actor.id) if tasks else build_back_to_menu()
        await _render(callback, render_tasks_list(tasks), markup)
    elif action == "settings":
        chats_repo = ChatRepository(session)
        chats = await chats_repo.list_tracked()
        await _render(callback, render_chat_list(chats), build_chat_list(chats))
    elif action == "help":
        await _render(callback, render_help(), build_back_to_menu())
    else:
        await callback.answer()
        return

    await callback.answer()


@router.callback_query(TaskCallback.filter(F.action == "open"))
async def on_task_open(
    callback: CallbackQuery,
    callback_data: TaskCallback,
    session: AsyncSession,
    actor: User,
) -> None:
    if callback.message is None or getattr(callback.message, "chat", None) is None:
        await callback.answer()
        return
    if callback.message.chat.type != "private":
        await callback.answer()
        return

    tasks = TaskRepository(session)
    users = UserRepository(session)
    task = await tasks.get(callback_data.task_id)
    if task is None:
        await callback.answer("Задача не найдена.", show_alert=True)
        return

    viewer_is_author = task.author_user_id == actor.id
    viewer_is_assignee = task.assignee_user_id == actor.id
    if not (viewer_is_author or viewer_is_assignee):
        await callback.answer("Эта задача не ваша.", show_alert=True)
        return

    author = await users.get(task.author_user_id) if task.author_user_id else None
    assignee = await users.get(task.assignee_user_id) if task.assignee_user_id else None

    await _render(
        callback,
        render_task_readonly_view(task, author, assignee, viewer_is_author),
        build_task_view_navigation(),
    )
    await callback.answer()


async def _render(callback: CallbackQuery, text: str, markup) -> None:
    try:
        await callback.message.edit_text(text, parse_mode="HTML", reply_markup=markup)
    except TelegramBadRequest as exc:
        msg = str(exc).lower()
        if "message is not modified" in msg:
            return
        with suppress(TelegramBadRequest):
            await callback.message.answer(text, parse_mode="HTML", reply_markup=markup)
