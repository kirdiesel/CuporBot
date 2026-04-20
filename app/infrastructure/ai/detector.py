"""TaskDetector Protocol + Stub-реализация.

API v2:
    async def detect(req) -> DetectionBatch
— батч из 0..N задач. Stub обычно возвращает 0 или 1 задачу, OpenAI — любое.
"""
from __future__ import annotations

import re
from typing import Protocol

from app.infrastructure.ai.schemas import (
    DetectionBatch,
    DetectionRequest,
    DetectionResult,
    UserCandidate,
)


class TaskDetector(Protocol):
    prompt_version: str
    model_name: str

    async def detect(self, request: DetectionRequest) -> DetectionBatch: ...


# ── Stub-детектор на регулярках ───────────────────────────────────────────
_ACK = re.compile(r"^\s*(ок|окей|хорошо|понял|договорились|принял|спасибо|благодарю)\b", re.I)
_FIRST_PERSON_FUTURE = re.compile(
    r"\b(я\s+(сделаю|подготовлю|отправлю|позвоню|займусь|сам|сама)|"
    r"займ[ую]сь|сделаю\s+сам|возьму\s+на\s+себя)\b",
    re.I,
)
_IMPERATIVE = re.compile(
    r"\b(сделай(те)?|подготовь(те)?|отправь(те)?|позвони(те)?|пришли(те)?|"
    r"проверь(те)?|напиши(те)?|оформи(те)?|заверши(те)?|разбери(сь|тесь)?)\b",
    re.I,
)
_NEED = re.compile(r"\b(нужно|надо|необходимо|требуется)\b", re.I)
_MENTION = re.compile(r"@([A-Za-z][A-Za-z0-9_]{3,})")


class StubTaskDetector:
    prompt_version = "stub_v2"
    model_name = "stub"

    async def detect(self, request: DetectionRequest) -> DetectionBatch:
        text = request.text.strip()
        if not text:
            return DetectionBatch(tasks=[], rationale_short="empty")

        if _ACK.search(text):
            return DetectionBatch(tasks=[], rationale_short="ack")

        self_assign = bool(_FIRST_PERSON_FUTURE.search(text))
        mentions = [m.group(1) for m in _MENTION.finditer(text)]
        imperative = bool(_IMPERATIVE.search(text))
        need = bool(_NEED.search(text))

        assignees = [UserCandidate(username=u) for u in mentions]

        if imperative or (need and mentions):
            summary = _summarize(text)
            task = DetectionResult(
                is_task=True,
                confidence=0.90,
                creator_candidate=UserCandidate(
                    username=request.author_username,
                    full_name=request.author_full_name,
                ),
                assignee_candidates=assignees,
                self_assignment=self_assign,
                task_summary=summary,
                task_description=text,
                priority="none",
                rationale_short="imperative_or_need_with_mention",
            )
            return DetectionBatch(tasks=[task], rationale_short="single")

        if need and self_assign:
            return DetectionBatch(tasks=[], rationale_short="self_future")

        if need:
            task = DetectionResult(
                is_task=True,
                confidence=0.62,
                task_summary=_summarize(text),
                task_description=text,
                priority="none",
                rationale_short="need_no_mention",
                creator_candidate=UserCandidate(
                    username=request.author_username,
                    full_name=request.author_full_name,
                ),
            )
            return DetectionBatch(tasks=[task], rationale_short="single_low")

        return DetectionBatch(tasks=[], rationale_short="no_signal")


def _summarize(text: str, *, limit: int = 80) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1] + "…"
