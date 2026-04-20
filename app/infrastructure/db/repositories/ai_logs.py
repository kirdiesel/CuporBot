"""AI decision log — append-only."""
from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import AIDecisionLog


class AIDecisionLogRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def append(
        self,
        *,
        chat_id: int | None,
        message_id: int | None,
        related_task_id: int | None,
        decision_type: str,
        confidence: float | None,
        prompt_version: str | None,
        model_name: str | None,
        input_snapshot: dict[str, Any] | None,
        output_snapshot: dict[str, Any] | None,
    ) -> AIDecisionLog:
        entry = AIDecisionLog(
            chat_id=chat_id,
            message_id=message_id,
            related_task_id=related_task_id,
            decision_type=decision_type,
            confidence=confidence,
            prompt_version=prompt_version,
            model_name=model_name,
            input_snapshot=input_snapshot,
            output_snapshot=output_snapshot,
        )
        self._session.add(entry)
        await self._session.flush()
        return entry
