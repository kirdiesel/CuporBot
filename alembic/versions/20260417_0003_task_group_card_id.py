"""tasks: group_card_message_id

Revision ID: 0003_task_group_card_id
Revises: 0002_task_dm_card_ids
Create Date: 2026-04-17
"""
from __future__ import annotations

from typing import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0003_task_group_card_id"
down_revision: str | None = "0002_task_dm_card_ids"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("group_card_message_id", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.drop_column("group_card_message_id")
