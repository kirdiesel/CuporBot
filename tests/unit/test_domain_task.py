"""Смоук-тесты для перечислений и matrix'а переходов (SPEC §2.2–2.3)."""
from __future__ import annotations

import pytest

from app.domain import (
    OPEN_STATUSES,
    TASK_STATUS_LABELS,
    TERMINAL_STATUSES,
    TRANSITIONS,
    TaskStatus,
    can_transition,
    is_open,
    is_terminal,
)


def test_terminal_statuses_are_not_open() -> None:
    assert OPEN_STATUSES.isdisjoint(TERMINAL_STATUSES)


def test_all_statuses_labeled() -> None:
    for status in TaskStatus:
        assert status in TASK_STATUS_LABELS


def test_terminal_has_no_outgoing_transitions() -> None:
    for status in TERMINAL_STATUSES:
        assert TRANSITIONS[status] == frozenset()


@pytest.mark.parametrize(
    "src,dst,ok",
    [
        (TaskStatus.NEW, TaskStatus.SENT, True),
        (TaskStatus.SENT, TaskStatus.IN_PROGRESS, True),
        (TaskStatus.IN_PROGRESS, TaskStatus.AWAITING_ACCEPTANCE, True),
        (TaskStatus.AWAITING_ACCEPTANCE, TaskStatus.CLOSED, True),
        (TaskStatus.AWAITING_ACCEPTANCE, TaskStatus.REWORK, True),
        (TaskStatus.REWORK, TaskStatus.AWAITING_ACCEPTANCE, True),
        # запрещено
        (TaskStatus.CLOSED, TaskStatus.NEW, False),
        (TaskStatus.NEW, TaskStatus.CLOSED, False),
        (TaskStatus.DECLINED, TaskStatus.IN_PROGRESS, False),
    ],
)
def test_transition_matrix(src: TaskStatus, dst: TaskStatus, ok: bool) -> None:
    assert can_transition(src, dst) is ok


def test_is_open_is_terminal() -> None:
    assert is_open(TaskStatus.IN_PROGRESS)
    assert not is_terminal(TaskStatus.IN_PROGRESS)
    assert is_terminal(TaskStatus.CLOSED)
    assert not is_open(TaskStatus.CLOSED)
