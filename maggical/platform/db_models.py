from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Float, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class RuntimeRecordMixin:
    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    organization_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    environment_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    agent_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    status: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    type: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    created_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class OrganizationRecord(RuntimeRecordMixin, Base):
    __tablename__ = "organizations"


class UserRecord(RuntimeRecordMixin, Base):
    __tablename__ = "users"


class ProviderConnectionRecord(RuntimeRecordMixin, Base):
    __tablename__ = "provider_connections"

    provider: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    credential_ref: Mapped[str | None] = mapped_column(String(240), nullable=True)
    default_model: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    created_by: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)


class EnvironmentRecord(RuntimeRecordMixin, Base):
    __tablename__ = "environments"


class CityNeighborhoodRecord(RuntimeRecordMixin, Base):
    __tablename__ = "city_neighborhoods"

    code: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)


class CityIngestionBatchRecord(RuntimeRecordMixin, Base):
    __tablename__ = "city_ingestion_batches"

    source_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(240), index=True, nullable=True)


class CityMetricSnapshotRecord(RuntimeRecordMixin, Base):
    __tablename__ = "city_metric_snapshots"

    neighborhood_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    source_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    metric: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


class InvestmentScenarioRecord(RuntimeRecordMixin, Base):
    __tablename__ = "investment_scenarios"

    neighborhood_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    model_version: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)


class EntityRecord(RuntimeRecordMixin, Base):
    __tablename__ = "entities"


class SourceRecord(RuntimeRecordMixin, Base):
    __tablename__ = "sources"


class ObservationRecord(RuntimeRecordMixin, Base):
    __tablename__ = "observations"

    source_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


class WorldAssertionRecord(RuntimeRecordMixin, Base):
    __tablename__ = "world_assertions"

    entity_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    predicate: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


class AgentRecord(RuntimeRecordMixin, Base):
    __tablename__ = "agents"

    owner_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    policy_set_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)


class AgentDeploymentRecord(RuntimeRecordMixin, Base):
    __tablename__ = "agent_deployments"

    provider_connection_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    model: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    deployed_by: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    deployed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True, nullable=True)


class GoalRecord(RuntimeRecordMixin, Base):
    __tablename__ = "goals"

    priority: Mapped[int | None] = mapped_column(Integer, index=True, nullable=True)


class PlanRecord(RuntimeRecordMixin, Base):
    __tablename__ = "plans"

    goal_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    version: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CapabilityRecord(RuntimeRecordMixin, Base):
    __tablename__ = "capabilities"
    __table_args__ = (UniqueConstraint("key", name="uq_capabilities_key"),)

    key: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    risk_class: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    healthy: Mapped[bool | None] = mapped_column(nullable=True)


class PolicySetRecord(RuntimeRecordMixin, Base):
    __tablename__ = "policy_sets"

    version: Mapped[str | None] = mapped_column(String(80), nullable=True)


class PolicyEvaluationRecord(RuntimeRecordMixin, Base):
    __tablename__ = "policy_evaluations"

    action_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    policy_set_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    decision: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)


class ActionRecord(RuntimeRecordMixin, Base):
    __tablename__ = "actions"
    __table_args__ = (
        UniqueConstraint(
            "agent_id",
            "capability",
            "idempotency_key",
            name="uq_actions_agent_capability_idempotency",
        ),
    )

    goal_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    plan_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    capability: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(240), index=True, nullable=True)
    operation_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)


class OperationRecord(RuntimeRecordMixin, Base):
    __tablename__ = "operations"

    action_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    operation_type: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    attempt: Mapped[int | None] = mapped_column(Integer, nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(240), index=True, nullable=True)
    queued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ApprovalRecord(RuntimeRecordMixin, Base):
    __tablename__ = "approvals"

    action_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)


class VerificationRecord(RuntimeRecordMixin, Base):
    __tablename__ = "verifications"

    action_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    method: Mapped[str | None] = mapped_column(String(120), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)


class MemoryRecord(RuntimeRecordMixin, Base):
    __tablename__ = "memories"

    kind: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    related_action_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)


class AuditEventRecord(RuntimeRecordMixin, Base):
    __tablename__ = "audit_events"

    actor_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)
    event_type: Mapped[str | None] = mapped_column(String(160), index=True, nullable=True)
    subject_type: Mapped[str | None] = mapped_column(String(120), index=True, nullable=True)
    subject_id: Mapped[str | None] = mapped_column(String(80), index=True, nullable=True)


Index("ix_world_assertions_env_predicate", WorldAssertionRecord.environment_id, WorldAssertionRecord.predicate)
Index("ix_audit_events_env_created", AuditEventRecord.environment_id, AuditEventRecord.created_at)
Index("ix_observations_env_received", ObservationRecord.environment_id, ObservationRecord.received_at)
Index("ix_operations_action_status", OperationRecord.action_id, OperationRecord.status)
Index("ix_deployments_agent_status", AgentDeploymentRecord.agent_id, AgentDeploymentRecord.status)
