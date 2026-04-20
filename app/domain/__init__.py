"""Pure domain types — no IO, no third-party frameworks except stdlib/pydantic."""

from app.domain.events import TaskEventType
from app.domain.policies import (
    DEFAULT_DEADLINE_POLICY,
    DEFAULT_THRESHOLDS,
    DEFAULT_TOUCH_POLICY,
    PRESETS,
    ConfidenceThresholds,
    DeadlinePolicy,
    TouchPolicy,
)
from app.domain.task import (
    OPEN_STATUSES,
    TASK_STATUS_LABELS,
    TERMINAL_STATUSES,
    TRANSITIONS,
    TaskCreatedVia,
    TaskPriority,
    TaskStatus,
    can_transition,
    is_open,
    is_terminal,
)

__all__ = [
    "DEFAULT_DEADLINE_POLICY",
    "DEFAULT_THRESHOLDS",
    "DEFAULT_TOUCH_POLICY",
    "OPEN_STATUSES",
    "PRESETS",
    "TASK_STATUS_LABELS",
    "TERMINAL_STATUSES",
    "TRANSITIONS",
    "ConfidenceThresholds",
    "DeadlinePolicy",
    "TaskCreatedVia",
    "TaskEventType",
    "TaskPriority",
    "TaskStatus",
    "TouchPolicy",
    "can_transition",
    "is_open",
    "is_terminal",
]
