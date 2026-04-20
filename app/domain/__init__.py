"""Pure domain types — no IO, no third-party frameworks except stdlib/pydantic."""

from app.domain.events import TaskEventType
from app.domain.policies import (
    PRESETS,
    ConfidenceThresholds,
    DEFAULT_THRESHOLDS,
    DeadlinePolicy,
    DEFAULT_DEADLINE_POLICY,
    TouchPolicy,
    DEFAULT_TOUCH_POLICY,
)
from app.domain.task import (
    OPEN_STATUSES,
    TERMINAL_STATUSES,
    TASK_STATUS_LABELS,
    TaskCreatedVia,
    TaskPriority,
    TaskStatus,
    TRANSITIONS,
    is_open,
    is_terminal,
    can_transition,
)

__all__ = [
    "TaskEventType",
    "TaskStatus",
    "TaskPriority",
    "TaskCreatedVia",
    "OPEN_STATUSES",
    "TERMINAL_STATUSES",
    "TASK_STATUS_LABELS",
    "TRANSITIONS",
    "is_open",
    "is_terminal",
    "can_transition",
    "TouchPolicy",
    "DEFAULT_TOUCH_POLICY",
    "PRESETS",
    "ConfidenceThresholds",
    "DEFAULT_THRESHOLDS",
    "DeadlinePolicy",
    "DEFAULT_DEADLINE_POLICY",
]
