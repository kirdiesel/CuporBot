"""Canonical task event types (see SPEC §2.3 — event log is sacred)."""
from __future__ import annotations

from enum import StrEnum


class TaskEventType(StrEnum):
    # Creation
    TASK_CREATED = "task_created"
    TASK_CONFIRMED = "task_confirmed"                   # ambiguity → "Да, создать"
    TASK_REJECTED = "task_rejected"                     # ambiguity → "Нет, пропустить"

    # Dispatch
    TASK_SENT = "task_sent"                             # DM delivered OR chat card posted
    TASK_DISPATCH_FAILED = "task_dispatch_failed"

    # Executor actions
    TASK_ACCEPTED = "task_accepted"
    TASK_DECLINED = "task_declined"
    TASK_SUBMITTED = "task_submitted"                   # "Готово"

    # Author actions on the submitted work
    TASK_CLOSED = "task_closed"                         # автор принял
    TASK_REWORK_REQUESTED = "task_rework_requested"     # автор вернул
    TASK_CANCELED = "task_canceled"

    # Edits
    TASK_UPDATED = "task_updated"                       # title/description edit
    TASK_DEADLINE_SET = "task_deadline_set"
    TASK_DEADLINE_CHANGED = "task_deadline_changed"
    ASSIGNEE_CHANGED = "assignee_changed"

    # Reminders
    REMINDER_SENT = "reminder_sent"                     # payload={"key": "touch_1"}

    # Ambiguity flow
    AMBIGUITY_PROMPT_SENT = "ambiguity_prompt_sent"

    # Assignee selection flow
    ASSIGNEE_ASK_SENT = "assignee_ask_sent"             # DM автору "Кому назначить?"
    GROUP_CLAIM_POSTED = "group_claim_posted"           # карточка в чат с тегами
    GROUP_CLAIM_TAKEN = "group_claim_taken"             # кто-то нажал "Взять в работу"

    # Clarification
    CLARIFICATION_QUESTION = "clarification_question"
    CLARIFICATION_ANSWER = "clarification_answer"
    CLARIFICATION_CLOSED = "clarification_closed"

    # Delegation
    DELEGATION_PROPOSED = "delegation_proposed"
    DELEGATION_APPROVED = "delegation_approved"
    DELEGATION_REJECTED = "delegation_rejected"

    # Multi-executor
    MULTI_EXECUTOR_PROMPT = "multi_executor_prompt"
    MULTI_EXECUTOR_RESOLVED = "multi_executor_resolved"

    # Auth escalations
    AUTH_ESCALATION_CREATED = "auth_escalation_created"
    AUTH_ESCALATION_RESOLVED = "auth_escalation_resolved"
