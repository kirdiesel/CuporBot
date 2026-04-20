"""Timing and threshold policies — pure value objects.

Separate from `app.config.Settings` because configuration maps 1:1 to presets
(see `PRESETS` below).
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Literal


@dataclass(frozen=True, slots=True)
class TouchPolicy:
    """Escalation windows starting from TASK_SENT event."""

    touch_1: timedelta                    # DM executor again
    touch_2: timedelta                    # DM executor + optional chat tag
    touch_author: timedelta               # DM author "исполнитель молчит"
    acceptance_warn_1: timedelta          # DM author "проверьте"
    acceptance_warn_2: timedelta          # DM author повторно


DEFAULT_TOUCH_POLICY = TouchPolicy(
    touch_1=timedelta(minutes=30),
    touch_2=timedelta(hours=2),
    touch_author=timedelta(hours=24),
    acceptance_warn_1=timedelta(hours=4),
    acceptance_warn_2=timedelta(hours=24),
)

FAST_TOUCH_POLICY = TouchPolicy(
    touch_1=timedelta(minutes=15),
    touch_2=timedelta(hours=1),
    touch_author=timedelta(hours=4),
    acceptance_warn_1=timedelta(hours=2),
    acceptance_warn_2=timedelta(hours=12),
)

SLOW_TOUCH_POLICY = TouchPolicy(
    touch_1=timedelta(hours=1),
    touch_2=timedelta(hours=4),
    touch_author=timedelta(hours=24),
    acceptance_warn_1=timedelta(hours=6),
    acceptance_warn_2=timedelta(hours=24),
)

PRESETS: dict[Literal["fast", "default", "slow"], TouchPolicy] = {
    "fast": FAST_TOUCH_POLICY,
    "default": DEFAULT_TOUCH_POLICY,
    "slow": SLOW_TOUCH_POLICY,
}


@dataclass(frozen=True, slots=True)
class DeadlinePolicy:
    warn_before: timedelta                # DL − 2h
    at_window: timedelta                  # DL ± 5m
    overdue_after: timedelta              # DL + 30m
    author_escalation_after: timedelta    # DL + 2h


DEFAULT_DEADLINE_POLICY = DeadlinePolicy(
    warn_before=timedelta(hours=2),
    at_window=timedelta(minutes=5),
    overdue_after=timedelta(minutes=30),
    author_escalation_after=timedelta(hours=2),
)


@dataclass(frozen=True, slots=True)
class ConfidenceThresholds:
    """AI-detection thresholds (see SPEC §6.3)."""

    auto_create: float = 0.85
    ask_author: float = 0.50


DEFAULT_THRESHOLDS = ConfidenceThresholds()
