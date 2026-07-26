from collections.abc import Iterable, Iterator, MutableMapping
from typing import Any, Generic, TypeVar

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from maggical.domain.schemas import (
    Action,
    Agent,
    AgentDeployment,
    Approval,
    AuditEvent,
    Capability,
    CityIngestionBatch,
    CityMetricSnapshot,
    CityNeighborhood,
    Entity,
    Environment,
    Goal,
    Memory,
    Observation,
    Operation,
    Organization,
    Plan,
    PolicyEvaluation,
    PolicySet,
    ProviderConnection,
    Source,
    User,
    Verification,
    WorldAssertion,
    InvestmentScenario,
)
from maggical.platform.db_models import (
    ActionRecord,
    AgentRecord,
    AgentDeploymentRecord,
    ApprovalRecord,
    AuditEventRecord,
    CapabilityRecord,
    CityIngestionBatchRecord,
    CityMetricSnapshotRecord,
    CityNeighborhoodRecord,
    EntityRecord,
    EnvironmentRecord,
    GoalRecord,
    InvestmentScenarioRecord,
    MemoryRecord,
    ObservationRecord,
    OperationRecord,
    OrganizationRecord,
    PlanRecord,
    PolicyEvaluationRecord,
    PolicySetRecord,
    ProviderConnectionRecord,
    SourceRecord,
    UserRecord,
    VerificationRecord,
    WorldAssertionRecord,
)


ModelT = TypeVar("ModelT", bound=BaseModel)


def _payload(model: BaseModel) -> dict[str, Any]:
    return model.model_dump(mode="json")


def _common_columns(model: BaseModel) -> dict[str, Any]:
    data = model.model_dump()
    return {
        "organization_id": data.get("organization_id"),
        "environment_id": data.get("environment_id"),
        "agent_id": data.get("agent_id"),
        "status": str(data["status"]) if data.get("status") is not None else None,
        "type": data.get("type"),
        "created_at": data.get("created_at"),
        "updated_at": data.get("updated_at"),
    }


def _record_columns(model: BaseModel) -> dict[str, Any]:
    data = model.model_dump()
    columns = _common_columns(model)
    columns.update(
        {
            "source_id": data.get("source_id"),
            "code": data.get("code"),
            "neighborhood_id": data.get("neighborhood_id"),
            "metric": data.get("metric"),
            "provider": data.get("provider"),
            "credential_ref": data.get("credential_ref"),
            "default_model": data.get("default_model"),
            "created_by": data.get("created_by"),
            "observed_at": data.get("observed_at"),
            "received_at": data.get("received_at"),
            "confidence": data.get("confidence"),
            "entity_id": data.get("entity_id"),
            "predicate": data.get("predicate"),
            "owner_id": data.get("owner_id"),
            "policy_set_id": data.get("policy_set_id"),
            "priority": data.get("priority"),
            "goal_id": data.get("goal_id"),
            "version": data.get("version"),
            "key": data.get("key"),
            "risk_class": data.get("risk_class"),
            "healthy": data.get("healthy"),
            "action_id": data.get("action_id"),
            "decision": str(data["decision"]) if data.get("decision") is not None else None,
            "plan_id": data.get("plan_id"),
            "capability": data.get("capability"),
            "idempotency_key": data.get("idempotency_key"),
            "operation_id": data.get("operation_id"),
            "provider_connection_id": data.get("provider_connection_id"),
            "model": data.get("model"),
            "deployed_by": data.get("deployed_by"),
            "deployed_at": data.get("deployed_at"),
            "operation_type": data.get("operation_type"),
            "attempt": data.get("attempt"),
            "queued_at": data.get("queued_at"),
            "started_at": data.get("started_at"),
            "completed_at": data.get("completed_at"),
            "decided_by": data.get("decided_by"),
            "method": data.get("method"),
            "kind": str(data["kind"]) if data.get("kind") is not None else None,
            "related_action_id": data.get("related_action_id"),
            "model_version": data.get("model_version"),
            "actor_id": data.get("actor_id"),
            "event_type": data.get("event_type"),
            "subject_type": data.get("subject_type"),
            "subject_id": data.get("subject_id"),
        }
    )
    return {key: value for key, value in columns.items() if value is not None}


class PersistedCollection(MutableMapping[str, ModelT], Generic[ModelT]):
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        record_type: type,
        schema_type: type[ModelT],
    ) -> None:
        self._session_factory = session_factory
        self._record_type = record_type
        self._schema_type = schema_type
        self._items: dict[str, ModelT] = {}
        self.reload()

    def reload(self) -> None:
        with self._session_factory() as session:
            records = session.scalars(select(self._record_type)).all()
            self._items = {
                record.id: self._schema_type.model_validate(record.payload) for record in records
            }

    def __getitem__(self, key: str) -> ModelT:
        return self._items[key]

    def __setitem__(self, key: str, value: ModelT) -> None:
        self._items[key] = value
        with self._session_factory() as session:
            record = session.get(self._record_type, key)
            payload = _payload(value)
            columns = {
                column: column_value
                for column, column_value in _record_columns(value).items()
                if hasattr(self._record_type, column)
            }
            if record is None:
                record = self._record_type(id=key, payload=payload, **columns)
                session.add(record)
            else:
                record.payload = payload
                for column, column_value in columns.items():
                    if hasattr(record, column):
                        setattr(record, column, column_value)
            session.commit()

    def __delitem__(self, key: str) -> None:
        del self._items[key]
        with self._session_factory() as session:
            record = session.get(self._record_type, key)
            if record is not None:
                session.delete(record)
                session.commit()

    def __iter__(self) -> Iterator[str]:
        return iter(self._items)

    def __len__(self) -> int:
        return len(self._items)

    def values(self) -> Iterable[ModelT]:  # type: ignore[override]
        return self._items.values()


COLLECTIONS: dict[str, tuple[type, type[BaseModel]]] = {
    "organizations": (OrganizationRecord, Organization),
    "users": (UserRecord, User),
    "provider_connections": (ProviderConnectionRecord, ProviderConnection),
    "environments": (EnvironmentRecord, Environment),
    "city_neighborhoods": (CityNeighborhoodRecord, CityNeighborhood),
    "city_ingestion_batches": (CityIngestionBatchRecord, CityIngestionBatch),
    "city_metric_snapshots": (CityMetricSnapshotRecord, CityMetricSnapshot),
    "investment_scenarios": (InvestmentScenarioRecord, InvestmentScenario),
    "entities": (EntityRecord, Entity),
    "sources": (SourceRecord, Source),
    "observations": (ObservationRecord, Observation),
    "world_assertions": (WorldAssertionRecord, WorldAssertion),
    "agents": (AgentRecord, Agent),
    "agent_deployments": (AgentDeploymentRecord, AgentDeployment),
    "goals": (GoalRecord, Goal),
    "plans": (PlanRecord, Plan),
    "capabilities": (CapabilityRecord, Capability),
    "policy_sets": (PolicySetRecord, PolicySet),
    "policy_evaluations": (PolicyEvaluationRecord, PolicyEvaluation),
    "actions": (ActionRecord, Action),
    "operations": (OperationRecord, Operation),
    "approvals": (ApprovalRecord, Approval),
    "verifications": (VerificationRecord, Verification),
    "memories": (MemoryRecord, Memory),
    "audit_events": (AuditEventRecord, AuditEvent),
}
