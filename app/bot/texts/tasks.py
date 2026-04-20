"""Тексты карточек задач и уведомлений в ЛС."""
from __future__ import annotations

from datetime import datetime
from html import escape

from app.bot.premium_emoji import EID, pe
from app.infrastructure.db.models import Task, User


_PRIORITY_LABEL = {
    "high": "высокий",
    "medium": "средний",
    "low": "низкий",
    "none": None,
}


def _mention(user: User | None) -> str:
    if user is None:
        return "—"
    if user.username:
        return f"@{escape(user.username)}"
    if user.full_name:
        return escape(user.full_name)
    return f"id{user.telegram_user_id}"


def _format_deadline(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    return dt.strftime("%d.%m в %H:%M")


def render_executor_card_sent(task: Task, author: User) -> str:
    """Карточка исполнителю сразу после dispatch."""
    lines = [f"{pe(EID.PAPERCLIP)} <b>#{task.id} · {escape(task.title)}</b>", ""]

    lines.append(f"{pe(EID.PROFILE)} От: {_mention(author)}")

    deadline = _format_deadline(task.deadline_at)
    if deadline:
        lines.append(f"{pe(EID.CALENDAR)} Срок: <b>{deadline}</b>")

    prio_label = _PRIORITY_LABEL.get(task.priority)
    if prio_label:
        lines.append(f"{pe(EID.TAG)} Приоритет: {prio_label}")

    if task.description:
        lines.append("")
        lines.append(f"<blockquote expandable>{escape(task.description)}</blockquote>")

    return "\n".join(lines)


def render_author_dispatch_confirmed(task: Task, assignee: User) -> str:
    """В ЛС автору — задача создана и ушла в работу исполнителю."""
    return (
        f"{pe(EID.WRITE)} Задача <b>#{task.id}</b> поручена {_mention(assignee)}.\n"
        f"«{escape(task.title)}»"
    )


def render_author_dispatch_blocked(task: Task, assignee: User) -> str:
    """В ЛС автору — исполнитель ещё не подписан на бота."""
    return (
        f"{pe(EID.BELL)} Исполнитель {_mention(assignee)} пока не написал мне в ЛС, "
        f"поэтому задача <b>#{task.id}</b> стоит в очереди. Я напомню, когда он подключится."
    )


def render_author_no_assignee(summary: str | None) -> str:
    """AI распознал задачу, но не указал исполнителя."""
    head = escape((summary or "").strip())
    return (
        f"{pe(EID.INFO)} Похоже, в чате прозвучало поручение, но я не понял, "
        f"кому его назначить."
        + (f"\n«{head}»" if head else "")
        + "\n\nПопробуйте переформулировать с @упоминанием — "
        "или добавлю кнопку «Взять в работу» в следующем спринте."
    )


def render_author_assignee_unknown(summary: str | None, username: str | None) -> str:
    """AI назвал исполнителя, но его нет среди участников нашего чата."""
    head = escape((summary or "").strip())
    who = f"@{escape(username)}" if username else "исполнитель"
    return (
        f"{pe(EID.INFO)} Я распознал поручение, но {who} ещё не писал в этот чат, "
        f"и я не могу сопоставить его с пользователем."
        + (f"\n«{head}»" if head else "")
        + "\n\nПопросите его отправить любое сообщение в чат — "
        "и я запомню его для следующих задач."
    )


def render_author_pick_assignee(task: Task) -> str:
    """UC-3B — «Кому назначить?» в ЛС автора."""
    title = escape(task.title)
    return (
        f"{pe(EID.PEOPLE)} <b>Кому назначить задачу #{task.id}?</b>\n"
        f"«{title}»\n\n"
        "Выберите одного из участников или пусть задачу возьмут из чата."
    )


def render_author_pick_manual_prompt(task: Task) -> str:
    return (
        f"{pe(EID.WRITE)} Напишите @username исполнителя для задачи #{task.id} "
        "одним сообщением."
    )


def render_author_pick_manual_not_found(username: str) -> str:
    return (
        f"{pe(EID.CROSS)} @{escape(username)} ещё не писал в этот чат — "
        f"я не могу его назначить. Попросите его написать что-нибудь в чат."
    )


def render_author_task_canceled(task: Task) -> str:
    return f"{pe(EID.CROSS)} Поручение <b>#{task.id}</b> отменено."


def render_author_task_waiting_chat(task: Task) -> str:
    return (
        f"{pe(EID.PEOPLE)} Поручение <b>#{task.id}</b> ждёт, пока кто-то возьмёт его "
        "из чата. В следующем апдейте появится кнопка в чате."
    )


def render_author_accepted(task: Task, assignee: User) -> str:
    return f"{pe(EID.SEND_UP)} {_mention(assignee)} принял задачу <b>#{task.id}</b>."


def render_author_declined(task: Task, assignee: User, reason: str | None) -> str:
    base = f"{pe(EID.CROSS)} {_mention(assignee)} отклонил задачу <b>#{task.id}</b>."
    if reason:
        base += f"\n\n<i>Причина:</i> {escape(reason)}"
    return base


def render_executor_card_in_progress(task: Task, author: User) -> str:
    """После принятия — карточка с кнопкой Готово (Итер 4)."""
    lines = [
        f"{pe(EID.PAPERCLIP)} <b>#{task.id} · {escape(task.title)}</b>",
        f"<i>Принята в работу.</i>",
        "",
        f"{pe(EID.PROFILE)} От: {_mention(author)}",
    ]
    deadline = _format_deadline(task.deadline_at)
    if deadline:
        lines.append(f"{pe(EID.CALENDAR)} Срок: <b>{deadline}</b>")
    if task.description:
        lines.append("")
        lines.append(f"<blockquote expandable>{escape(task.description)}</blockquote>")
    return "\n".join(lines)


def render_executor_card_declined(task: Task) -> str:
    return f"{pe(EID.CROSS)} Задача <b>#{task.id}</b> отклонена."


def render_executor_submitted_readonly(task: Task, author: User) -> str:
    """После 'Готово' у исполнителя — карточка без кнопок, ждём автора."""
    lines = [
        f"{pe(EID.PAPERCLIP)} <b>#{task.id} · {escape(task.title)}</b>",
        f"{pe(EID.GIFT)} Сдано. Жду проверки {_mention(author)}.",
    ]
    if task.description:
        lines.append("")
        lines.append(f"<blockquote expandable>{escape(task.description)}</blockquote>")
    return "\n".join(lines)


def render_executor_card_rework(task: Task, author: User, comment: str) -> str:
    """Карточка исполнителю: автор просит доработать."""
    lines = [
        f"{pe(EID.PAPERCLIP)} <b>#{task.id} · {escape(task.title)}</b>",
        f"{pe(EID.PENCIL)} {_mention(author)} просит доработать.",
        "",
        f"<blockquote>{escape(comment)}</blockquote>",
    ]
    deadline = _format_deadline(task.deadline_at)
    if deadline:
        lines.append("")
        lines.append(f"{pe(EID.CALENDAR)} Срок: <b>{deadline}</b>")
    return "\n".join(lines)


def render_executor_card_closed(task: Task, author: User) -> str:
    """После того, как автор принял работу."""
    return (
        f"{pe(EID.CHECK)} Задача <b>#{task.id}</b> принята {_mention(author)}. Спасибо!"
    )


def render_author_review_card(task: Task, assignee: User, note: str | None) -> str:
    """Карточка автору: исполнитель сдал, нужно проверить."""
    lines = [
        f"{pe(EID.GIFT)} <b>#{task.id} · {escape(task.title)}</b>",
        f"{_mention(assignee)} сдал задачу. Проверьте результат.",
    ]
    if note:
        lines.append("")
        lines.append(f"<blockquote expandable>{escape(note)}</blockquote>")
    elif task.description:
        lines.append("")
        lines.append(f"<blockquote expandable>{escape(task.description)}</blockquote>")
    return "\n".join(lines)


def render_author_review_closed(task: Task, assignee: User) -> str:
    """Автор принял работу — подтверждение в ЛС автора."""
    return f"{pe(EID.CHECK)} Задача <b>#{task.id}</b> закрыта. Спасибо {_mention(assignee)}!"


def render_author_review_rework_requested(task: Task, assignee: User) -> str:
    """Автор отправил на доработку — подтверждение в ЛС автора."""
    return f"{pe(EID.PENCIL)} Задача <b>#{task.id}</b> отправлена на доработку {_mention(assignee)}."


def render_author_rework_prompt(task: Task) -> str:
    """ForceReply-запрос комментария к доработке."""
    return (
        f"{pe(EID.PENCIL)} Что нужно поправить в задаче <b>#{task.id}</b>?\n"
        "Напишите одним сообщением — я передам исполнителю."
    )


def render_ambiguity_prompt(summary: str, quote: str) -> str:
    head = escape(summary.strip()) if summary else "—"
    q = escape(quote.strip())[:200]
    return (
        f"{pe(EID.INFO)} Похоже, в чате прозвучало поручение, но я не уверен. "
        f"Создать задачу?\n\n«{head}»\n<blockquote>{q}</blockquote>"
    )


def render_author_live_card(
    task: Task,
    assignee: User | None,
    *,
    rework_comment: str | None = None,
) -> str:
    """Единый рендер «живой» карточки задачи в ЛС автора — под любой статус."""
    title = escape(task.title)
    head = f"{pe(EID.PAPERCLIP)} <b>#{task.id} · {title}</b>"

    status = task.status
    who = _mention(assignee)
    deadline = _format_deadline(task.deadline_at)

    def _body_lines() -> list[str]:
        lines: list[str] = []
        lines.append(f"{pe(EID.PROFILE)} Исполнитель: {who}")
        if deadline:
            lines.append(f"{pe(EID.CALENDAR)} Срок: <b>{deadline}</b>")
        return lines

    if status == "new":
        # Ещё не отправлено исполнителю (например, DM-blocked).
        state = f"{pe(EID.BELL)} Ждёт, пока исполнитель откроет ЛС с ботом"
        lines = [head, state, ""] + _body_lines()
    elif status == "sent":
        state = f"{pe(EID.SEND_UP)} Поручено, ждём принятия"
        lines = [head, state, ""] + _body_lines()
    elif status in ("in_progress",):
        state = f"{pe(EID.WRITE)} В работе"
        lines = [head, state, ""] + _body_lines()
    elif status == "rework":
        state = f"{pe(EID.PENCIL)} На доработке"
        lines = [head, state, ""] + _body_lines()
        if rework_comment:
            lines.append("")
            lines.append(f"<blockquote expandable>{escape(rework_comment)}</blockquote>")
    elif status == "awaiting_acceptance":
        state = f"{pe(EID.GIFT)} Сдано, требуется проверка"
        lines = [head, state, ""] + _body_lines()
    elif status == "closed":
        state = f"{pe(EID.CHECK)} Выполнено"
        lines = [head, state, ""] + _body_lines()
    elif status == "declined":
        state = f"{pe(EID.CROSS)} Исполнитель отклонил"
        lines = [head, state, ""] + _body_lines()
    elif status == "canceled":
        state = f"{pe(EID.CROSS)} Отменено"
        lines = [head, state]
    else:
        state = f"Статус: {escape(status)}"
        lines = [head, state, ""] + _body_lines()

    if task.description:
        lines.append("")
        lines.append(f"<blockquote expandable>{escape(task.description)}</blockquote>")
    return "\n".join(lines)
