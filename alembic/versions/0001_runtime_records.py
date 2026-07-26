"""create runtime primitive tables

Revision ID: 0001_runtime_records
Revises:
Create Date: 2026-07-24 13:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_runtime_records"
down_revision: str | None = None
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


def create_record_table(name: str, *extra: sa.Column, constraints: Sequence[sa.Constraint] = ()) -> None:
    op.create_table(name, *common_columns(), *extra, *constraints)
    op.create_index(f"ix_{name}_organization_id", name, ["organization_id"])
    op.create_index(f"ix_{name}_environment_id", name, ["environment_id"])
    op.create_index(f"ix_{name}_agent_id", name, ["agent_id"])
    op.create_index(f"ix_{name}_status", name, ["status"])
    op.create_index(f"ix_{name}_type", name, ["type"])


def upgrade() -> None:
    create_record_table("organizations")
    create_record_table("users")
    create_record_table("environments")
    create_record_table("entities")
    create_record_table("sources")
    create_record_table(
        "observations",
        sa.Column("source_id", sa.String(length=80), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
    )
    create_record_table(
        "world_assertions",
        sa.Column("entity_id", sa.String(length=80), nullable=True),
        sa.Column("predicate", sa.String(length=160), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
    )
    create_record_table(
        "agents",
        sa.Column("owner_id", sa.String(length=80), nullable=True),
        sa.Column("policy_set_id", sa.String(length=80), nullable=True),
    )
    create_record_table("goals", sa.Column("priority", sa.Integer(), nullable=True))
    create_record_table(
        "plans",
        sa.Column("goal_id", sa.String(length=80), nullable=True),
        sa.Column("version", sa.Integer(), nullable=True),
    )
    create_record_table(
        "capabilities",
        sa.Column("key", sa.String(length=160), nullable=True),
        sa.Column("risk_class", sa.String(length=80), nullable=True),
        sa.Column("healthy", sa.Boolean(), nullable=True),
        constraints=[sa.UniqueConstraint("key", name="uq_capabilities_key")],
    )
    create_record_table("policy_sets", sa.Column("version", sa.String(length=80), nullable=True))
    create_record_table(
        "policy_evaluations",
        sa.Column("action_id", sa.String(length=80), nullable=True),
        sa.Column("policy_set_id", sa.String(length=80), nullable=True),
        sa.Column("decision", sa.String(length=80), nullable=True),
    )
    create_record_table(
        "actions",
        sa.Column("goal_id", sa.String(length=80), nullable=True),
        sa.Column("plan_id", sa.String(length=80), nullable=True),
        sa.Column("capability", sa.String(length=160), nullable=True),
        sa.Column("idempotency_key", sa.String(length=240), nullable=True),
        constraints=[
            sa.UniqueConstraint(
                "agent_id",
                "capability",
                "idempotency_key",
                name="uq_actions_agent_capability_idempotency",
            )
        ],
    )
    create_record_table(
        "approvals",
        sa.Column("action_id", sa.String(length=80), nullable=True),
        sa.Column("decided_by", sa.String(length=80), nullable=True),
    )
    create_record_table(
        "verifications",
        sa.Column("action_id", sa.String(length=80), nullable=True),
        sa.Column("method", sa.String(length=120), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
    )
    create_record_table(
        "memories",
        sa.Column("kind", sa.String(length=80), nullable=True),
        sa.Column("related_action_id", sa.String(length=80), nullable=True),
    )
    create_record_table(
        "audit_events",
        sa.Column("actor_id", sa.String(length=80), nullable=True),
        sa.Column("event_type", sa.String(length=160), nullable=True),
        sa.Column("subject_type", sa.String(length=120), nullable=True),
        sa.Column("subject_id", sa.String(length=80), nullable=True),
    )

    for table, columns in {
        "observations": ["source_id", "observed_at", "received_at"],
        "world_assertions": ["entity_id", "predicate"],
        "agents": ["owner_id", "policy_set_id"],
        "goals": ["priority"],
        "plans": ["goal_id"],
        "capabilities": ["key", "risk_class"],
        "policy_evaluations": ["action_id", "policy_set_id", "decision"],
        "actions": ["goal_id", "plan_id", "capability", "idempotency_key"],
        "approvals": ["action_id", "decided_by"],
        "verifications": ["action_id"],
        "memories": ["kind", "related_action_id"],
        "audit_events": ["actor_id", "event_type", "subject_type", "subject_id"],
    }.items():
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])

    op.create_index("ix_world_assertions_env_predicate", "world_assertions", ["environment_id", "predicate"])
    op.create_index("ix_audit_events_env_created", "audit_events", ["environment_id", "created_at"])
    op.create_index("ix_observations_env_received", "observations", ["environment_id", "received_at"])


def downgrade() -> None:
    for table in [
        "audit_events",
        "memories",
        "verifications",
        "approvals",
        "actions",
        "policy_evaluations",
        "policy_sets",
        "capabilities",
        "plans",
        "goals",
        "agents",
        "world_assertions",
        "observations",
        "sources",
        "entities",
        "environments",
        "users",
        "organizations",
    ]:
        op.drop_table(table)
