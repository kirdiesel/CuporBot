"""Weekly report (UC-16)."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from html import escape

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.premium_emoji import EID, pe
from app.domain import OPEN_STATUSES, TaskEventType
from app.infrastructure.db.models import Chat, Task, TaskEvent, User


@dataclass(slots=True)
class WeeklyReport:
    text_html: str


async def build_weekly_report(
    session: AsyncSession, *, chat: Chat, period_days: int = 7,
) -> WeeklyReport:
    now = datetime.now()
    since = now - timedelta(days=period_days)

    # Открытые задачи этого чата
    open_stmt = select(Task).where(
        Task.chat_id == chat.id,
        Task.status.in_([s.value for s in OPEN_STATUSES]),
    )
    open_tasks = list((await session.execute(open_stmt)).scalars().all())

    # Закрыто за период
    closed_stmt = select(Task).where(
        Task.chat_id == chat.id,
        Task.status == "closed",
        Task.completed_at >= since,
    )
    closed_tasks = list((await session.execute(closed_stmt)).scalars().all())

    # Просрочено: open && deadline < now || is_overdue
    overdue_tasks = [
        t for t in open_tasks
        if t.is_overdue or (t.deadline_at is not None and t.deadline_at < now)
    ]

    # Топ-5 самых старых открытых
    oldest = sorted(open_tasks, key=lambda t: t.created_at)[:5]

    # Нагрузка по исполнителям за период
    delivered = Counter()
    for t in closed_tasks:
        if t.assignee_user_id is not None:
            delivered[t.assignee_user_id] += 1

    # Имена исполнителей
    users_ids = {t.assignee_user_id for t in open_tasks + closed_tasks if t.assignee_user_id}
    users_map: dict[int, User] = {}
    if users_ids:
        rows = await session.execute(select(User).where(User.id.in_(users_ids)))
        users_map = {u.id: u for u in rows.scalars().all()}

    def who(uid: int | None) -> str:
        if uid is None:
            return "—"
        u = users_map.get(uid)
        if u is None:
            return "—"
        return f"@{escape(u.username)}" if u.username else escape(u.full_name or f"id{u.telegram_user_id}")

    lines: list[str] = []
    title = escape(chat.title or "—")
    lines.append(f"{pe(EID.CHART_UP)} <b>Отчёт · {title}</b>")
    lines.append(f"<i>за последние {period_days} дн.</i>\n")

    lines.append(f"— Открытых: <b>{len(open_tasks)}</b>")
    lines.append(f"— Выполнено: <b>{len(closed_tasks)}</b>")
    lines.append(f"— Просрочено: <b>{len(overdue_tasks)}</b>")

    if oldest:
        lines.append("\n<b>Самые старые открытые:</b>")
        for t in oldest:
            days = (now - t.created_at).days
            lines.append(f"• #{t.id} · {escape(t.title[:40])} — {days} дн, {who(t.assignee_user_id)}")

    if delivered:
        lines.append("\n<b>Нагрузка (закрыто):</b>")
        for uid, count in delivered.most_common():
            lines.append(f"• {who(uid)}: {count}")

    if overdue_tasks:
        lines.append("\n<b>Просрочены:</b>")
        for t in overdue_tasks[:10]:
            lines.append(f"• #{t.id} · {escape(t.title[:40])} — {who(t.assignee_user_id)}")

    return WeeklyReport(text_html="\n".join(lines))
