"""StatesGroup-ы на разные сценарии ввода."""
from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class AssigneePickFSM(StatesGroup):
    waiting_for_username = State()


class ReworkNoteFSM(StatesGroup):
    waiting_for_comment = State()


class DeclineReasonFSM(StatesGroup):
    waiting_for_reason = State()


class DeadlineInputFSM(StatesGroup):
    waiting_for_value = State()


class ReassignUsernameFSM(StatesGroup):
    waiting_for_username = State()


class ClarificationFSM(StatesGroup):
    waiting_for_question = State()
    waiting_for_answer = State()


class DelegationFSM(StatesGroup):
    waiting_for_reason = State()
