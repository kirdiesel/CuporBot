"""Pydantic-модели детектора задач v2 (multi-task + context)."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Priority = Literal["high", "medium", "low", "none"]


class UserCandidate(BaseModel):
    username: str | None = None
    full_name: str | None = None


class CandidateHint(BaseModel):
    username: str | None = None
    full_name: str | None = None
    weight: float


class ContextMessage(BaseModel):
    telegram_message_id: int
    author_username: str | None = None
    author_full_name: str | None = None
    text: str
    minutes_ago: int = 0


class DetectionRequest(BaseModel):
    chat_id: int
    message_id: int
    author_username: str | None = None
    author_full_name: str | None = None
    text: str
    reply_text: str | None = None
    reply_author_username: str | None = None
    reply_author_full_name: str | None = None
    known_participants: list[UserCandidate] = Field(default_factory=list)
    soft_signals: list[CandidateHint] = Field(default_factory=list)
    context_window: list[ContextMessage] = Field(default_factory=list)
    chat_timezone: str = "Europe/Moscow"
    now_in_chat_tz: datetime


class DetectionResult(BaseModel):
    is_task: bool = True
    confidence: float = Field(ge=0.0, le=1.0)
    creator_candidate: UserCandidate | None = None
    assignee_candidates: list[UserCandidate] = Field(default_factory=list)
    self_assignment: bool = False
    task_summary: str | None = Field(default=None, max_length=160)
    task_description: str | None = None
    deadline_text: str | None = None
    deadline_at: datetime | None = None
    priority: Priority = "none"
    topic_signature: str | None = None
    rationale_short: str | None = None
    context_source_message_ids: list[int] = Field(default_factory=list)

    @field_validator("task_summary", mode="before")
    @classmethod
    def _trim_summary(cls, v):
        return v.strip() if isinstance(v, str) else v


class DetectionBatch(BaseModel):
    tasks: list[DetectionResult] = Field(default_factory=list)
    rationale_short: str | None = None

    @property
    def first_task(self) -> DetectionResult | None:
        return self.tasks[0] if self.tasks else None

    @property
    def is_any_task(self) -> bool:
        return bool(self.tasks)

    @property
    def is_task(self) -> bool:
        return self.first_task.is_task if self.first_task is not None else False

    @property
    def confidence(self) -> float:
        return self.first_task.confidence if self.first_task is not None else 0.0

    @property
    def assignee_candidates(self) -> list[UserCandidate]:
        return self.first_task.assignee_candidates if self.first_task is not None else []
