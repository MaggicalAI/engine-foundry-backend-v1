"""add durable operations

Revision ID: 0002_operations
Revises: 0001_runtime_records
Create Date: 2026-07-25 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_operations"
down_revision: str | None = "0001_runtime_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def common_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.String(length=80), primary_key=True),
        sa.Column("organization_id", sa.String(length=80), nullable=True),
        sa.Column("environment_id", sa.String(length=80), nullable=True),
        sa.Column("agent_id", sa.String(length=80), nullable=True),
        sa.Column("status", sa.String(length=80), nullable=True),
        sa.Column("type", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payload", sa.JSON(), nullable=False),
    ]


def upgrade() -> None:
    op.add_column("actions", sa.Column("operation_id", sa.String(length=80), nullable=True))
    op.create_index("ix_actions_operation_id", "actions", ["operation_id"])

    op.create_table(
        "operations",
        *common_columns(),
        sa.Column("action_id", sa.String(length=80), nullable=True),
        sa.Column("operation_type", sa.String(length=160), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=True),
        sa.Column("idempotency_key", sa.String(length=240), nullable=True),
        sa.Column("queued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    for column in ["organization_id", "environment_id", "agent_id", "status", "type"]:
        op.create_index(f"ix_operations_{column}", "operations", [column])
    for column in ["action_id", "operation_type", "idempotency_key"]:
        op.create_index(f"ix_operations_{column}", "operations", [column])
    op.create_index("ix_operations_action_status", "operations", ["action_id", "status"])


def downgrade() -> None:
    op.drop_table("operations")
    op.drop_index("ix_actions_operation_id", table_name="actions")
    op.drop_column("actions", "operation_id")
