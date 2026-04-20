"""Versioned CallbackData factories.

Bump the version suffix whenever the payload shape changes — old buttons in
users' chats keep parsing via the previous class, we just register a dedicated
"expired" handler that tells them to reopen the menu.
"""
from __future__ import annotations

from aiogram.filters.callback_data import CallbackData


class HomeCallback(CallbackData, prefix="home_v1"):
    """Navigation within the main menu tree."""

    action: str   # "menu" | "tasks" | "orders" | "chats" | "settings" | "help"


class TaskCallback(CallbackData, prefix="task_v1"):
    """Actions the executor takes on their task card."""

    action: str   # accept | decline | clarify | delegate | submit | open
    task_id: int


class ReviewCallback(CallbackData, prefix="review_v1"):
    """Author actions on AWAITING_ACCEPTANCE tasks."""

    action: str   # accept | rework | cancel
    task_id: int


class AuthorTaskCallback(CallbackData, prefix="author_v1"):
    """Author actions on a task he owns (in ЛС)."""

    action: str   # reassign | deadline | edit | cancel | open_in_chat
    task_id: int


class AmbiguityCallback(CallbackData, prefix="amb_v1"):
    """UC-2.5 response."""

    action: str   # create | skip | later
    message_id: int


class AssigneeCallback(CallbackData, prefix="assign_v1"):
    """UC-3B picker in ЛС автора."""

    action: str   # pick | manual | let_anyone | cancel
    task_id: int
    value: str = ""    # telegram_user_id or empty


class GroupClaimCallback(CallbackData, prefix="claim_v1"):
    """Chat-card button (see SPEC §4.2).

    actions:
      - take  — исполнитель жмёт «Принять в работу»
      - done  — исполнитель жмёт «Готово»
    """

    action: str
    task_id: int


class SettingsCallback(CallbackData, prefix="set_v1"):
    tab: str
    chat_id: int
    field: str = ""
    value: str = ""


class DeadlinePresetCallback(CallbackData, prefix="dl_v1"):
    task_id: int
    preset: str   # tomorrow | plus3d | week | plus2w | manual | clear
