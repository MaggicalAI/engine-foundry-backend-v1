from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from maggical.domain.enums import (
    ActionStatus,
    AgentStatus,
    ApprovalStatus,
    AutonomyLevel,
    ConnectionStatus,
    DeploymentStatus,
    FactStatus,
    GoalStatus,
    MemoryKind,
    OperationStatus,
    PlanStatus,
    PolicyDecision,
    ProviderKind,
    RuntimeStatus,
    VerificationStatus,
)


def utc_now() -> datetime:
    return datetime.now(UTC)


class APIModel(BaseModel):
    model_config = ConfigDict(extra="forbid", use_enum_values=True)


class Organization(APIModel):
    id: str
    name: str
    status: RuntimeStatus = RuntimeStatus.ACTIVE
    created_at: datetime = Field(default_factory=utc_now)


class User(APIModel):
    id: str
    organization_id: str
    email: str
    name: str
    roles: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class OperatorContext(APIModel):
    operator_id: str
    organization_id: str
    roles: list[str] = Field(default_factory=list)


class SecretReferenceHealth(APIModel):
    credential_ref: str
    resolvable: bool
    backend: str
    reason: str | None = None


class ProviderConnectionCreate(APIModel):
    name: str
    kind: ProviderKind = ProviderKind.LLM
    provider: str
    credential_ref: str
    default_model: str | None = None
    allowed_models: list[str] = Field(default_factory=list)
    base_url: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProviderConnection(ProviderConnectionCreate):
    id: str
    organization_id: str
    status: ConnectionStatus = ConnectionStatus.CONNECTED
    created_by: str | None = None
    last_checked_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class ProviderConnectionPatch(APIModel):
    name: str | None = None
    status: ConnectionStatus | None = None
    credential_ref: str | None = None
    default_model: str | None = None
    allowed_models: list[str] | None = None
    base_url: str | None = None
    metadata: dict[str, Any] | None = None


class EnvironmentCreate(APIModel):
    name: str
    type: str
    geometry: dict[str, Any] = Field(default_factory=dict)
    timezone: str = "UTC"
    coordinate_system: str = "EPSG:4326"
    ontology_version: str = "world.v1"


class Environment(EnvironmentCreate):
    id: str
    organization_id: str
    status: RuntimeStatus = RuntimeStatus.ACTIVE
    created_at: datetime = Field(default_factory=utc_now)


class EntityCreate(APIModel):
    environment_id: str
    type: str
    geometry: dict[str, Any] = Field(default_factory=dict)
    attributes: dict[str, Any] = Field(default_factory=dict)
    valid_from: datetime = Field(default_factory=utc_now)
    valid_to: datetime | None = None


class Entity(EntityCreate):
    id: str
    created_at: datetime = Field(default_factory=utc_now)


class SourceCreate(APIModel):
    environment_id: str
    name: str
    type: str
    reliability: float = Field(default=0.8, ge=0, le=1)
    metadata: dict[str, Any] = Field(default_factory=dict)


class Source(SourceCreate):
    id: str
    status: RuntimeStatus = RuntimeStatus.ACTIVE
    last_seen_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)


class ObservationCreate(APIModel):
    source_id: str
    entity_id: str | None = None
    observed_at: datetime = Field(default_factory=utc_now)
    type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0.8, ge=0, le=1)
    evidence_uri: str | None = None
    schema_version: str = "1.0"


class Observation(ObservationCreate):
    id: str
    environment_id: str
    received_at: datetime = Field(default_factory=utc_now)


class WorldAssertion(APIModel):
    id: str
    environment_id: str
    entity_id: str | None = None
    predicate: str
    value: dict[str, Any]
    status: FactStatus = FactStatus.CONFIRMED
    confidence: float = Field(ge=0, le=1)
    valid_from: datetime = Field(default_factory=utc_now)
    valid_to: datetime | None = None
    stale_after: datetime | None = None
    observation_ids: list[str] = Field(default_factory=list)
    updated_at: datetime = Field(default_factory=utc_now)


class AgentCreate(APIModel):
    name: str
    environment_id: str
    autonomy: AutonomyLevel = AutonomyLevel.APPROVAL_REQUIRED
    model_provider: str = "external"
    owner_id: str
    policy_set_id: str = "pol_default"
    capability_ids: list[str] = Field(default_factory=list)
    description: str | None = None


class Agent(AgentCreate):
    id: str
    organization_id: str
    status: AgentStatus = AgentStatus.PAUSED
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class AgentPatch(APIModel):
    name: str | None = None
    status: AgentStatus | None = None
    autonomy: AutonomyLevel | None = None
    policy_set_id: str | None = None
    capability_ids: list[str] | None = None
    description: str | None = None


class AgentDeploymentCreate(APIModel):
    provider_connection_id: str
    model: str | None = None
    deployed_by: str
    runtime_config: dict[str, Any] = Field(default_factory=dict)


class AgentDeployment(AgentDeploymentCreate):
    id: str
    organization_id: str
    environment_id: str
    agent_id: str
    status: DeploymentStatus = DeploymentStatus.ACTIVE
    deployed_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class GoalCreate(APIModel):
    objective: str
    success_conditions: list[dict[str, Any]] = Field(default_factory=list)
    failure_conditions: list[dict[str, Any]] = Field(default_factory=list)
    deadline: datetime | None = None
    priority: int = Field(default=50, ge=0, le=100)


class Goal(GoalCreate):
    id: str
    agent_id: str
    environment_id: str
    status: GoalStatus = GoalStatus.ACTIVE
    progress: float = Field(default=0, ge=0, le=1)
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class PlanStep(APIModel):
    order: int
    description: str
    capability: str | None = None
    expected_outcome: dict[str, Any] = Field(default_factory=dict)


class PlanCreate(APIModel):
    agent_id: str
    triggering_world_state: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    steps: list[PlanStep] = Field(default_factory=list)
    expected_outcomes: list[dict[str, Any]] = Field(default_factory=list)
    risk_assessment: dict[str, Any] = Field(default_factory=dict)
    required_capabilities: list[str] = Field(default_factory=list)


class Plan(PlanCreate):
    id: str
    goal_id: str
    version: int = 1
    status: PlanStatus = PlanStatus.PROPOSED
    policy_evaluation_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class CapabilityCreate(APIModel):
    key: str
    name: str
    description: str
    input_schema: dict[str, Any] = Field(default_factory=dict)
    output_schema: dict[str, Any] = Field(default_factory=dict)
    credential_ref: str | None = None
    risk_class: str = "low"
    idempotency_supported: bool = True
    timeout_seconds: int = 30
    geographic_availability: list[str] = Field(default_factory=list)
    cost_model: dict[str, Any] = Field(default_factory=dict)
    verification_method: str = "provider_confirmation"
    healthy: bool = True


class Capability(CapabilityCreate):
    id: str
    created_at: datetime = Field(default_factory=utc_now)


class PolicyRule(APIModel):
    id: str
    effect: PolicyDecision
    description: str
    expression: str


class PolicySetCreate(APIModel):
    name: str
    version: str = "1.0"
    rules: list[PolicyRule] = Field(default_factory=list)


class PolicySet(PolicySetCreate):
    id: str
    organization_id: str
    created_at: datetime = Field(default_factory=utc_now)


class PolicyEvaluationRequest(APIModel):
    agent_id: str
    capability: str
    input: dict[str, Any] = Field(default_factory=dict)
    estimated_cost: float = 0
    risk_class: str | None = None
    world_state_freshness_seconds: int | None = None


class PolicyEvaluation(APIModel):
    id: str
    policy_set_id: str
    action_id: str | None = None
    decision: PolicyDecision
    reasons: list[str] = Field(default_factory=list)
    constraints: dict[str, Any] = Field(default_factory=dict)
    evaluated_at: datetime = Field(default_factory=utc_now)
    policy_version: str


class ActionProposal(APIModel):
    agent_id: str
    goal_id: str
    plan_id: str | None = None
    capability: str
    input: dict[str, Any] = Field(default_factory=dict)
    expected_outcome: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str
    estimated_cost: float = 0
    location: dict[str, Any] | None = None


class ExecutionReceipt(APIModel):
    provider: str
    external_id: str
    dispatched_at: datetime = Field(default_factory=utc_now)
    payload: dict[str, Any] = Field(default_factory=dict)


class Action(ActionProposal):
    id: str
    environment_id: str
    status: ActionStatus = ActionStatus.PROPOSED
    policy_evaluation_id: str | None = None
    approval_id: str | None = None
    operation_id: str | None = None
    execution_receipt: ExecutionReceipt | None = None
    verification_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class Operation(APIModel):
    id: str
    action_id: str
    agent_id: str
    environment_id: str
    operation_type: str
    status: OperationStatus = OperationStatus.QUEUED
    attempt: int = Field(default=1, ge=1)
    max_attempts: int = Field(default=3, ge=1)
    timeout_seconds: int = Field(default=30, ge=1)
    idempotency_key: str
    input: dict[str, Any] = Field(default_factory=dict)
    receipt: ExecutionReceipt | None = None
    error: dict[str, Any] | None = None
    queued_at: datetime = Field(default_factory=utc_now)
    started_at: datetime | None = None
    completed_at: datetime | None = None
    updated_at: datetime = Field(default_factory=utc_now)


class Approval(APIModel):
    id: str
    action_id: str
    agent_id: str
    status: ApprovalStatus = ApprovalStatus.PENDING
    requested_reason: str
    payload_hash: str
    policy_version: str
    decision_reason: str | None = None
    decided_by: str | None = None
    decided_at: datetime | None = None
    expires_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)


class ApprovalDecision(APIModel):
    decided_by: str
    reason: str


class Verification(APIModel):
    id: str
    action_id: str
    method: str
    status: VerificationStatus = VerificationStatus.PENDING
    evidence: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=0, ge=0, le=1)
    verified_at: datetime | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)


class VerificationDecision(APIModel):
    decided_by: str
    reason: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    confidence: float = Field(default=1, ge=0, le=1)


class MemoryCreate(APIModel):
    agent_id: str
    environment_id: str
    kind: MemoryKind
    summary: str
    content: dict[str, Any] = Field(default_factory=dict)
    related_action_id: str | None = None
    related_observation_ids: list[str] = Field(default_factory=list)


class Memory(MemoryCreate):
    id: str
    created_at: datetime = Field(default_factory=utc_now)


class AuditEvent(APIModel):
    id: str
    organization_id: str
    environment_id: str | None = None
    actor_id: str | None = None
    event_type: str
    subject_type: str
    subject_id: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class EnvironmentQuery(APIModel):
    geometry: dict[str, Any] | None = None
    entity_types: list[str] = Field(default_factory=list)
    conditions: list[str] = Field(default_factory=list)
    as_of: datetime | None = None


class CityNeighborhoodCreate(APIModel):
    environment_id: str
    canonical_name: str
    code: str
    geometry: dict[str, Any] = Field(default_factory=dict)
    aliases: list[str] = Field(default_factory=list)
    attributes: dict[str, Any] = Field(default_factory=dict)


class CityNeighborhood(CityNeighborhoodCreate):
    id: str
    created_at: datetime = Field(default_factory=utc_now)


class CityMetricInput(APIModel):
    neighborhood_id: str
    metric: str
    value: float
    unit: str
    observed_at: datetime = Field(default_factory=utc_now)
    confidence: float = Field(default=0.8, ge=0, le=1)
    evidence_uri: str | None = None
    dimensions: dict[str, Any] = Field(default_factory=dict)


class CityIngestionRequest(APIModel):
    source_id: str
    idempotency_key: str = Field(min_length=1, max_length=240)
    schema_version: str = "city-metric.v1"
    records: list[CityMetricInput] = Field(min_length=1, max_length=1000)


class CityMetricSnapshot(APIModel):
    id: str
    environment_id: str
    neighborhood_id: str
    source_id: str
    observation_id: str
    metric: str
    value: float
    unit: str
    observed_at: datetime
    confidence: float = Field(ge=0, le=1)
    evidence_uri: str | None = None
    dimensions: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class CityIngestionBatch(APIModel):
    id: str
    environment_id: str
    source_id: str
    idempotency_key: str
    schema_version: str
    records_received: int
    observation_ids: list[str] = Field(default_factory=list)
    metric_snapshot_ids: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class NeighborhoodContext(APIModel):
    neighborhood: CityNeighborhood
    metrics: list[CityMetricSnapshot] = Field(default_factory=list)
    source_count: int = 0
    average_confidence: float = Field(default=0, ge=0, le=1)
    freshness_score: float = Field(default=0, ge=0, le=1)
    generated_at: datetime = Field(default_factory=utc_now)


class FinancialAssumptions(APIModel):
    currency: str = "USD"
    initial_investment: float = Field(gt=0)
    holding_period_years: int = Field(default=5, ge=1, le=30)
    annual_gross_revenue: float = Field(ge=0)
    occupancy_rate: float = Field(default=0.9, ge=0, le=1)
    annual_operating_cost: float = Field(ge=0)
    annual_revenue_growth: float = Field(default=0.03, ge=-0.5, le=1)
    annual_cost_growth: float = Field(default=0.03, ge=-0.5, le=1)
    discount_rate: float = Field(default=0.12, gt=0, le=1)
    exit_value: float = Field(default=0, ge=0)


class ScenarioShock(APIModel):
    name: str
    revenue_multiplier: float = Field(default=1, ge=0, le=3)
    cost_multiplier: float = Field(default=1, ge=0, le=3)
    exit_value_multiplier: float = Field(default=1, ge=0, le=3)
    annual_growth_delta: float = Field(default=0, ge=-0.5, le=0.5)


class SimulationCase(APIModel):
    name: str
    cash_flows: list[float]
    net_present_value: float
    internal_rate_of_return: float | None = None
    total_return: float


class InvestmentScenarioCreate(APIModel):
    name: str
    neighborhood_id: str
    assumptions: FinancialAssumptions
    use_city_market_adjustment: bool = True
    shocks: list[ScenarioShock] = Field(default_factory=list)
    requested_by: str | None = None


class InvestmentScenario(InvestmentScenarioCreate):
    id: str
    organization_id: str
    environment_id: str
    model_version: str
    city_context_snapshot: dict[str, Any] = Field(default_factory=dict)
    cases: list[SimulationCase] = Field(default_factory=list)
    recommendation: str
    recommendation_reasons: list[str] = Field(default_factory=list)
    confidence: float = Field(default=0, ge=0, le=1)
    created_at: datetime = Field(default_factory=utc_now)


class AgentState(APIModel):
    agent: Agent
    environment: Environment
    goals: list[Goal]
    world: list[WorldAssertion]
    active_plan: Plan | None = None
    recent_actions: list[Action]
    recent_operations: list[Operation] = Field(default_factory=list)
    pending_approvals: list[Approval]
    memories: list[Memory]
    capabilities: list[Capability]


class Overview(APIModel):
    runtime_status: RuntimeStatus
    organizations: int
    environments: int
    agents: int
    running_agents: int
    pending_approvals: int
    actions_by_status: dict[str, int]
    operations_by_status: dict[str, int] = Field(default_factory=dict)
    degraded_systems: list[str] = Field(default_factory=list)


class OperatorDashboard(APIModel):
    context: OperatorContext
    overview: Overview
    provider_connections: list[ProviderConnection]
    deployments: list[AgentDeployment]
    agents: list[Agent]
    pending_approvals: list[Approval]
    pending_verifications: list[Verification]
    active_operations: list[Operation]
    recent_audit_events: list[AuditEvent]
