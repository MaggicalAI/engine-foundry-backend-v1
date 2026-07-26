"""add operator provider connections and deployments

Revision ID: 0003_operator_connections
Revises: 0002_operations
Create Date: 2026-07-26 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_operator_connections"
down_revision: str | None = "0002_operations"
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


def create_common_indexes(table_name: str) -> None:
    for column in ["organization_id", "environment_id", "agent_id", "status", "type"]:
        op.create_index(f"ix_{table_name}_{column}", table_name, [column])


def upgrade() -> None:
    op.create_table(
        "provider_connections",
        *common_columns(),
        sa.Column("provider", sa.String(length=120), nullable=True),
        sa.Column("credential_ref", sa.String(length=240), nullable=True),
        sa.Column("default_model", sa.String(length=160), nullable=True),
        sa.Column("created_by", sa.String(length=80), nullable=True),
    )
    create_common_indexes("provider_connections")
    for column in ["provider", "default_model", "created_by"]:
        op.create_index(f"ix_provider_connections_{column}", "provider_connections", [column])

    op.create_table(
        "agent_deployments",
        *common_columns(),
        sa.Column("provider_connection_id", sa.String(length=80), nullable=True),
        sa.Column("model", sa.String(length=160), nullable=True),
        sa.Column("deployed_by", sa.String(length=80), nullable=True),
        sa.Column("deployed_at", sa.DateTime(timezone=True), nullable=True),
    )
    create_common_indexes("agent_deployments")
    for column in ["provider_connection_id", "model", "deployed_by", "deployed_at"]:
        op.create_index(f"ix_agent_deployments_{column}", "agent_deployments", [column])
    op.create_index(
        "ix_deployments_agent_status",
        "agent_deployments",
        ["agent_id", "status"],
    )


def downgrade() -> None:
    op.drop_table("agent_deployments")
    op.drop_table("provider_connections")
