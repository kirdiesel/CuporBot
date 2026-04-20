"""Тексты chat-карточки поручения (SPEC §4.2)."""
from __future__ import annotations

from datetime import datetime
from html import escape

from app.bot.premium_emoji import EID, pe
from app.infrastructure.db.models import Task, User


def _mention(user: User | None) -> str:
    if user is None:
        return "—"
    if user.username:
        return f"@{escape(user.username)}"
    if user.full_name:
        # HTML-упоминание по telegram_user_id: Telegram оживит клик в профиль.
        return f'<a href="tg://user?id={user.telegram_user_id}">{escape(user.full_name)}</a>'
    return f"id{user.telegram_user_id}"


def _deadline(dt: datetime | None) -> str | None:
    return dt.strftime("%d.%m в %H:%M") if dt else None


def _head(task: Task) -> str:
    return f"{pe(EID.PAPERCLIP)} <b>#{task.id} · {escape(task.title)}</b>"


def render_group_phase_a(task: Task, author: User, candidates: list[User]) -> str:
    """Фаза A — поручение ждёт, кто возьмёт. Исполнитель ещё не определён."""
    lines = [
        _head(task),
        f"{pe(EID.PROFILE)} От: {_mention(author)}",
        f"{pe(EID.BELL)} Кто возьмёт поручение?",
    ]
    if candidates:
        tags = " ".join(_mention(c) for c in candidates[:5])
        lines.append(f"{pe(EID.PEOPLE)} Кандидаты: {tags}")
    dl = _deadline(task.deadline_at)
    if dl:
        lines.append(f"{pe(EID.CALENDAR)} Срок: <b>{dl}</b>")
    return "\n".join(lines)


def render_group_phase_b(task: Task, author: User, assignee: User) -> str:
    """Ждём принятия (DM исполнителю не дошла)."""
    lines = [
        _head(task),
        f"{pe(EID.PROFILE)} От: {_mention(author)} · Исполнитель: {_mention(assignee)}",
        f"{pe(EID.BELL)} Откройте этого бота в личке или нажмите кнопку ниже.",
    ]
    dl = _deadline(task.deadline_at)
    if dl:
        lines.append(f"{pe(EID.CALENDAR)} Срок: <b>{dl}</b>")
    return "\n".join(lines)


def render_group_phase_c(task: Task, author: User, assignee: User) -> str:
    """В работе."""
    lines = [
        _head(task),
        f"{pe(EID.PROFILE)} От: {_mention(author)} · Исполнитель: {_mention(assignee)}",
        f"{pe(EID.WRITE)} В работе",
    ]
    dl = _deadline(task.deadline_at)
    if dl:
        lines.append(f"{pe(EID.CALENDAR)} Срок: <b>{dl}</b>")
    return "\n".join(lines)


def render_group_phase_d(task: Task, author: User, assignee: User) -> str:
    """Сдано, ждёт проверки автора."""
    return "\n".join([
        _head(task),
        f"{pe(EID.PROFILE)} От: {_mention(author)} · Исполнитель: {_mention(assignee)}",
        f"{pe(EID.GIFT)} Сдано, ждёт проверки автора",
    ])


def render_group_phase_e(task: Task, author: User, assignee: User) -> str:
    """Выполнено (терминал)."""
    when = task.completed_at.strftime("%d.%m в %H:%M") if task.completed_at else ""
    tail = f" · {when}" if when else ""
    return "\n".join([
        _head(task),
        f"{pe(EID.PROFILE)} От: {_mention(author)} · Исполнитель: {_mention(assignee)}",
        f"{pe(EID.CHECK)} Выполнено{tail}",
    ])


def render_group_phase_canceled(task: Task, author: User) -> str:
    return "\n".join([
        _head(task),
        f"{pe(EID.PROFILE)} От: {_mention(author)}",
        f"{pe(EID.CROSS)} Отменено автором",
    ])


def render_group_phase_declined(task: Task, author: User, assignee: User) -> str:
    return "\n".join([
        _head(task),
        f"{pe(EID.PROFILE)} От: {_mention(author)} · Исполнитель: {_mention(assignee)}",
        f"{pe(EID.CROSS)} Исполнитель отклонил",
    ])


def render_group_rework_note(task: Task, author: User, assignee: User) -> str:
    """REWORK — пока состояние в чате условно «в работе»."""
    return "\n".join([
        _head(task),
        f"{pe(EID.PROFILE)} От: {_mention(author)} · Исполнитель: {_mention(assignee)}",
        f"{pe(EID.PENCIL)} Автор отправил на доработку",
    ])
