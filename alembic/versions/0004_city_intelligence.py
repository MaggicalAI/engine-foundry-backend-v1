"""add city intelligence and investment simulation records

Revision ID: 0004_city_intelligence
Revises: 0003_operator_connections
Create Date: 2026-07-26 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op


revision: str = "0004_city_intelligence"
down_revision: str | None = "0003_operator_connections"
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
    op.create_table("city_neighborhoods", *common_columns(), sa.Column("code", sa.String(120)))
    create_common_indexes("city_neighborhoods")
    op.create_index("ix_city_neighborhoods_code", "city_neighborhoods", ["code"])

    op.create_table(
        "city_ingestion_batches",
        *common_columns(),
        sa.Column("source_id", sa.String(80)),
        sa.Column("idempotency_key", sa.String(240)),
        sa.UniqueConstraint("source_id", "idempotency_key", name="uq_city_ingestion_source_key"),
    )
    create_common_indexes("city_ingestion_batches")
    op.create_index("ix_city_ingestion_batches_source_id", "city_ingestion_batches", ["source_id"])
    op.create_index(
        "ix_city_ingestion_batches_idempotency_key", "city_ingestion_batches", ["idempotency_key"]
    )

    op.create_table(
        "city_metric_snapshots",
        *common_columns(),
        sa.Column("neighborhood_id", sa.String(80)),
        sa.Column("source_id", sa.String(80)),
        sa.Column("metric", sa.String(160)),
        sa.Column("observed_at", sa.DateTime(timezone=True)),
        sa.Column("confidence", sa.Float()),
    )
    create_common_indexes("city_metric_snapshots")
    for column in ["neighborhood_id", "source_id", "metric", "observed_at"]:
        op.create_index(f"ix_city_metric_snapshots_{column}", "city_metric_snapshots", [column])
    op.create_index(
        "ix_city_metrics_neighborhood_metric_time",
        "city_metric_snapshots",
        ["neighborhood_id", "metric", "observed_at"],
    )

    op.create_table(
        "investment_scenarios",
        *common_columns(),
        sa.Column("neighborhood_id", sa.String(80)),
        sa.Column("model_version", sa.String(80)),
    )
    create_common_indexes("investment_scenarios")
    op.create_index("ix_investment_scenarios_neighborhood_id", "investment_scenarios", ["neighborhood_id"])
    op.create_index("ix_investment_scenarios_model_version", "investment_scenarios", ["model_version"])


def downgrade() -> None:
    op.drop_table("investment_scenarios")
    op.drop_table("city_metric_snapshots")
    op.drop_table("city_ingestion_batches")
    op.drop_table("city_neighborhoods")
