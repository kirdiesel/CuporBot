"""Task domain primitives: statuses, priorities, transitions.

Rules (see SPEC §2.2, §2.3):
- ACCEPTED merged into IN_PROGRESS (one status).
- OVERDUE is a flag (Task.is_overdue), not a status.
- DELEGATED is an event, not a status — `delegation_approved` changes assignee
  and the status stays the same (or returns to SENT on new dispatch).
- Only `TaskStateService` may perform transitions — this module defines the
  allowed graph.
"""
from __future__ import annotations

from enum import StrEnum


class TaskStatus(StrEnum):
    NEW = "new"
    SENT = "sent"
    IN_PROGRESS = "in_progress"
    REWORK = "rework"
    AWAITING_ACCEPTANCE = "awaiting_acceptance"
    CLOSED = "closed"
    DECLINED = "declined"
    CANCELED = "canceled"


OPEN_STATUSES: frozenset[TaskStatus] = frozenset(
    {
        TaskStatus.NEW,
        TaskStatus.SENT,
        TaskStatus.IN_PROGRESS,
        TaskStatus.REWORK,
        TaskStatus.AWAITING_ACCEPTANCE,
    }
)

TERMINAL_STATUSES: frozenset[TaskStatus] = frozenset(
    {TaskStatus.CLOSED, TaskStatus.DECLINED, TaskStatus.CANCELED}
)

TASK_STATUS_LABELS: dict[TaskStatus, str] = {
    TaskStatus.NEW: "новая",
    TaskStatus.SENT: "отправлена",
    TaskStatus.IN_PROGRESS: "в работе",
    TaskStatus.REWORK: "на доработке",
    TaskStatus.AWAITING_ACCEPTANCE: "на приёмке",
    TaskStatus.CLOSED: "выполнена",
    TaskStatus.DECLINED: "отклонена",
    TaskStatus.CANCELED: "отменена",
}


# Allowed transitions. Keys are source statuses.
TRANSITIONS: dict[TaskStatus, frozenset[TaskStatus]] = {
    TaskStatus.NEW: frozenset({TaskStatus.SENT, TaskStatus.IN_PROGRESS, TaskStatus.CANCELED}),
    TaskStatus.SENT: frozenset(
        {TaskStatus.IN_PROGRESS, TaskStatus.DECLINED, TaskStatus.CANCELED, TaskStatus.NEW}
    ),
    TaskStatus.IN_PROGRESS: frozenset(
        {TaskStatus.AWAITING_ACCEPTANCE, TaskStatus.CLOSED, TaskStatus.CANCELED, TaskStatus.SENT}
    ),
    TaskStatus.REWORK: frozenset(
        {TaskStatus.AWAITING_ACCEPTANCE, TaskStatus.CANCELED, TaskStatus.IN_PROGRESS}
    ),
    TaskStatus.AWAITING_ACCEPTANCE: frozenset(
        {TaskStatus.CLOSED, TaskStatus.REWORK, TaskStatus.CANCELED}
    ),
    TaskStatus.CLOSED: frozenset(),
    TaskStatus.DECLINED: frozenset(),
    TaskStatus.CANCELED: frozenset(),
}


class TaskPriority(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


class TaskCreatedVia(StrEnum):
    AI_AUTO = "ai_auto"
    AI_CONFIRMED = "ai_confirmed"
    MANUAL = "manual"
    CHAT_CLAIM = "chat_claim"


def is_open(status: TaskStatus | str) -> bool:
    return TaskStatus(status) in OPEN_STATUSES


def is_terminal(status: TaskStatus | str) -> bool:
    return TaskStatus(status) in TERMINAL_STATUSES


def can_transition(current: TaskStatus | str, target: TaskStatus | str) -> bool:
    return TaskStatus(target) in TRANSITIONS[TaskStatus(current)]
