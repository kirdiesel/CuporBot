"""tasks: author/executor DM card message_ids

Revision ID: 0002_task_dm_card_ids
Revises: 0001_initial_schema
Create Date: 2026-04-17
"""
from __future__ import annotations

from typing import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0002_task_dm_card_ids"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.add_column(sa.Column("author_dm_message_id", sa.BigInteger(), nullable=True))
        batch.add_column(sa.Column("executor_dm_message_id", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("tasks") as batch:
        batch.drop_column("executor_dm_message_id")
        batch.drop_column("author_dm_message_id")
