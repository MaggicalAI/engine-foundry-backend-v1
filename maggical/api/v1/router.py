import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from maggical.api.v1.errors import translate_error
from maggical.domain.enums import AgentStatus, DeploymentStatus, PlanStatus
from maggical.domain.schemas import (
    Action,
    ActionProposal,
    Agent,
    AgentCreate,
    AgentDeployment,
    AgentDeploymentCreate,
    AgentPatch,
    AgentState,
    Approval,
    ApprovalDecision,
    AuditEvent,
    Capability,
    CapabilityCreate,
    CityIngestionBatch,
    CityIngestionRequest,
    CityNeighborhood,
    CityNeighborhoodCreate,
    Entity,
    EntityCreate,
    Environment,
    EnvironmentCreate,
    EnvironmentQuery,
    Goal,
    GoalCreate,
    InvestmentScenario,
    InvestmentScenarioCreate,
    Memory,
    MemoryCreate,
    Observation,
    ObservationCreate,
    Operation,
    NeighborhoodContext,
    OperatorContext,
    OperatorDashboard,
    Overview,
    Plan,
    PlanCreate,
    PolicyEvaluation,
    PolicyEvaluationRequest,
    PolicySet,
    PolicySetCreate,
    ProviderConnection,
    ProviderConnectionCreate,
    ProviderConnectionPatch,
    Source,
    SourceCreate,
    Verification,
    VerificationDecision,
    WorldAssertion,
)
from maggical.platform.dependencies import get_store
from maggical.platform.dependencies import get_operator_context
from maggical.platform.secrets import SecretResolver, get_secret_resolver
from maggical.platform.store import NotFoundError, RuntimeStore


router = APIRouter()
Store = Annotated[RuntimeStore, Depends(get_store)]
Operator = Annotated[OperatorContext, Depends(get_operator_context)]
Secrets = Annotated[SecretResolver, Depends(get_secret_resolver)]


def require_organization(item_organization_id: str, context: OperatorContext) -> None:
    if item_organization_id != context.organization_id:
        raise HTTPException(status_code=403, detail="resource is outside operator organization")


@router.get("/health")
def health(store: Store) -> dict[str, str | int]:
    return {
        "status": "ok",
        "runtime": "maggical",
        "agents": len(store.agents),
        "environments": len(store.environments),
    }


@router.get("/overview", response_model=Overview)
def overview(store: Store) -> Overview:
    return store.overview()


@router.get("/organizations")
def list_organizations(store: Store):
    return list(store.organizations.values())


@router.get("/users")
def list_users(store: Store):
    return list(store.users.values())


@router.get("/operator/context", response_model=OperatorContext)
def operator_context(context: Operator) -> OperatorContext:
    return context


@router.get("/operator/dashboard", response_model=OperatorDashboard)
def operator_dashboard(store: Store, context: Operator) -> OperatorDashboard:
    return store.operator_dashboard(context)


@router.post("/provider-connections", response_model=ProviderConnection)
def create_provider_connection(
    data: ProviderConnectionCreate,
    store: Store,
    context: Operator,
    created_by: str | None = None,
) -> ProviderConnection:
    try:
        return store.create_provider_connection(
            context.organization_id,
            data,
            created_by or context.operator_id,
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/provider-connections", response_model=list[ProviderConnection])
def list_provider_connections(
    store: Store,
    context: Operator,
    kind: str | None = None,
    status: str | None = None,
) -> list[ProviderConnection]:
    return store.list_provider_connections(context.organization_id, kind, status)


@router.get("/provider-connections/{connection_id}", response_model=ProviderConnection)
def get_provider_connection(
    connection_id: str, store: Store, context: Operator
) -> ProviderConnection:
    try:
        connection = store.get(store.provider_connections, connection_id, "provider connection")
        require_organization(connection.organization_id, context)
        return connection
    except Exception as exc:
        raise translate_error(exc) from exc


@router.patch("/provider-connections/{connection_id}", response_model=ProviderConnection)
def patch_provider_connection(
    connection_id: str, data: ProviderConnectionPatch, store: Store, context: Operator
) -> ProviderConnection:
    try:
        connection = store.get(store.provider_connections, connection_id, "provider connection")
        require_organization(connection.organization_id, context)
        return store.patch_provider_connection(connection_id, data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/provider-connections/{connection_id}/health")
def provider_connection_health(
    connection_id: str, store: Store, context: Operator, secrets: Secrets
) -> dict:
    try:
        connection = store.get(store.provider_connections, connection_id, "provider connection")
        require_organization(connection.organization_id, context)
        health = store.provider_connection_health(connection_id)
        secret_health = secrets.health(connection.credential_ref)
        return health | {
            "credential_ref": secret_health.credential_ref,
            "credential_resolvable": secret_health.resolvable,
            "credential_backend": secret_health.backend,
            "credential_reason": secret_health.reason,
        }
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/environments", response_model=Environment)
def create_environment(
    data: EnvironmentCreate,
    store: Store,
    organization_id: str = Query(default="org_demo"),
) -> Environment:
    try:
        return store.create_environment(organization_id, data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/environments")
def list_environments(store: Store) -> list[Environment]:
    return list(store.environments.values())


@router.get("/environments/{environment_id}", response_model=Environment)
def get_environment(environment_id: str, store: Store) -> Environment:
    try:
        return store.get(store.environments, environment_id, "environment")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/environments/{environment_id}/entities", response_model=Entity)
def create_entity(environment_id: str, data: EntityCreate, store: Store) -> Entity:
    try:
        return store.create_entity(data.model_copy(update={"environment_id": environment_id}))
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/environments/{environment_id}/entities", response_model=list[Entity])
def list_entities(
    environment_id: str,
    store: Store,
    entity_types: Annotated[list[str] | None, Query()] = None,
) -> list[Entity]:
    try:
        return store.list_environment_entities(environment_id, entity_types)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/environments/{environment_id}/query", response_model=list[WorldAssertion])
def query_environment(environment_id: str, query: EnvironmentQuery, store: Store) -> list[WorldAssertion]:
    try:
        entity_ids = {
            entity.id
            for entity in store.list_environment_entities(environment_id, query.entity_types or None)
        }
        return [
            assertion
            for assertion in store.list_world_state(environment_id)
            if not entity_ids or assertion.entity_id in entity_ids
        ]
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/environments/{environment_id}/state", response_model=list[WorldAssertion])
def get_environment_state(environment_id: str, store: Store) -> list[WorldAssertion]:
    try:
        return store.list_world_state(environment_id)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/environments/{environment_id}/changes", response_model=list[AuditEvent])
def get_environment_changes(environment_id: str, store: Store) -> list[AuditEvent]:
    try:
        return store.list_environment_changes(environment_id)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/city/neighborhoods", response_model=CityNeighborhood)
def create_city_neighborhood(data: CityNeighborhoodCreate, store: Store) -> CityNeighborhood:
    try:
        return store.create_city_neighborhood(data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/city/environments/{environment_id}/neighborhoods", response_model=list[CityNeighborhood])
def list_city_neighborhoods(environment_id: str, store: Store) -> list[CityNeighborhood]:
    try:
        return store.city_intelligence_service.list_neighborhoods(environment_id)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/city/neighborhoods/{neighborhood_id}/context", response_model=NeighborhoodContext)
def get_neighborhood_context(neighborhood_id: str, store: Store) -> NeighborhoodContext:
    try:
        return store.city_neighborhood_context(neighborhood_id)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/city/ingestion", response_model=CityIngestionBatch)
def ingest_city_metrics(data: CityIngestionRequest, store: Store) -> CityIngestionBatch:
    try:
        return store.ingest_city_metrics(data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/city/scenarios", response_model=InvestmentScenario)
def create_investment_scenario(data: InvestmentScenarioCreate, store: Store) -> InvestmentScenario:
    try:
        return store.create_investment_scenario(data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/city/environments/{environment_id}/scenarios", response_model=list[InvestmentScenario])
def list_investment_scenarios(
    environment_id: str, store: Store, neighborhood_id: str | None = None
) -> list[InvestmentScenario]:
    try:
        return store.city_intelligence_service.list_scenarios(environment_id, neighborhood_id)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/city/scenarios/{scenario_id}", response_model=InvestmentScenario)
def get_investment_scenario(scenario_id: str, store: Store) -> InvestmentScenario:
    try:
        return store.get(store.investment_scenarios, scenario_id, "investment scenario")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/sources", response_model=Source)
def create_source(data: SourceCreate, store: Store) -> Source:
    try:
        return store.create_source(data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/sources", response_model=list[Source])
def list_sources(store: Store) -> list[Source]:
    return list(store.sources.values())


@router.get("/sources/{source_id}/health")
def source_health(source_id: str, store: Store) -> dict:
    try:
        return store.source_health(source_id)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/observations", response_model=Observation)
def create_observation(data: ObservationCreate, store: Store) -> Observation:
    try:
        return store.create_observation(data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/observations/batch", response_model=list[Observation])
def create_observations_batch(data: list[ObservationCreate], store: Store) -> list[Observation]:
    try:
        return [store.create_observation(item) for item in data]
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/observations/{observation_id}", response_model=Observation)
def get_observation(observation_id: str, store: Store) -> Observation:
    try:
        return store.get(store.observations, observation_id, "observation")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/agents", response_model=Agent)
def create_agent(
    data: AgentCreate,
    store: Store,
    organization_id: str = Query(default="org_demo"),
) -> Agent:
    try:
        return store.create_agent(organization_id, data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/agents", response_model=list[Agent])
def list_agents(store: Store) -> list[Agent]:
    return list(store.agents.values())


@router.get("/agents/{agent_id}", response_model=Agent)
def get_agent(agent_id: str, store: Store) -> Agent:
    try:
        return store.get(store.agents, agent_id, "agent")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.patch("/agents/{agent_id}", response_model=Agent)
def patch_agent(agent_id: str, data: AgentPatch, store: Store) -> Agent:
    try:
        return store.patch_agent(agent_id, data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/agents/{agent_id}/deploy", response_model=Agent)
def deploy_agent(agent_id: str, store: Store) -> Agent:
    try:
        return store.set_agent_status(agent_id, AgentStatus.RUNNING, "agent.deployed")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/agents/{agent_id}/deployments", response_model=AgentDeployment)
def create_agent_deployment(
    agent_id: str, data: AgentDeploymentCreate, store: Store, context: Operator
) -> AgentDeployment:
    try:
        agent = store.get(store.agents, agent_id, "agent")
        require_organization(agent.organization_id, context)
        if data.deployed_by != context.operator_id:
            raise HTTPException(status_code=403, detail="deployment actor must match operator")
        return store.create_agent_deployment(agent_id, data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/agent-deployments", response_model=list[AgentDeployment])
def list_agent_deployments(
    store: Store,
    context: Operator,
    agent_id: str | None = None,
    environment_id: str | None = None,
    status: str | None = None,
) -> list[AgentDeployment]:
    return store.list_agent_deployments(
        agent_id=agent_id,
        environment_id=environment_id,
        organization_id=context.organization_id,
        status=status,
    )


@router.get("/agent-deployments/{deployment_id}", response_model=AgentDeployment)
def get_agent_deployment(
    deployment_id: str, store: Store, context: Operator
) -> AgentDeployment:
    try:
        deployment = store.get(store.agent_deployments, deployment_id, "agent deployment")
        require_organization(deployment.organization_id, context)
        return deployment
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/agent-deployments/{deployment_id}/pause", response_model=AgentDeployment)
def pause_agent_deployment(
    deployment_id: str, store: Store, context: Operator
) -> AgentDeployment:
    try:
        deployment = store.get(store.agent_deployments, deployment_id, "agent deployment")
        require_organization(deployment.organization_id, context)
        return store.update_agent_deployment_status(
            deployment_id, DeploymentStatus.PAUSED, "agent_deployment.paused"
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/agent-deployments/{deployment_id}/resume", response_model=AgentDeployment)
def resume_agent_deployment(
    deployment_id: str, store: Store, context: Operator
) -> AgentDeployment:
    try:
        deployment = store.get(store.agent_deployments, deployment_id, "agent deployment")
        require_organization(deployment.organization_id, context)
        return store.update_agent_deployment_status(
            deployment_id, DeploymentStatus.ACTIVE, "agent_deployment.resumed"
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/agent-deployments/{deployment_id}/terminate", response_model=AgentDeployment)
def terminate_agent_deployment(
    deployment_id: str, store: Store, context: Operator
) -> AgentDeployment:
    try:
        deployment = store.get(store.agent_deployments, deployment_id, "agent deployment")
        require_organization(deployment.organization_id, context)
        return store.update_agent_deployment_status(
            deployment_id, DeploymentStatus.TERMINATED, "agent_deployment.terminated"
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/agents/{agent_id}/pause", response_model=Agent)
def pause_agent(agent_id: str, store: Store) -> Agent:
    try:
        return store.set_agent_status(agent_id, AgentStatus.PAUSED, "agent.paused")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/agents/{agent_id}/resume", response_model=Agent)
def resume_agent(agent_id: str, store: Store) -> Agent:
    try:
        return store.set_agent_status(agent_id, AgentStatus.RUNNING, "agent.resumed")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/agents/{agent_id}/terminate", response_model=Agent)
def terminate_agent(agent_id: str, store: Store) -> Agent:
    try:
        return store.set_agent_status(agent_id, AgentStatus.TERMINATED, "agent.terminated")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/agents/{agent_id}/state", response_model=AgentState)
def get_agent_state(agent_id: str, store: Store) -> dict:
    try:
        return store.agent_state(agent_id)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/agents/{agent_id}/stream")
def stream_agent(agent_id: str, store: Store) -> StreamingResponse:
    try:
        store.get(store.agents, agent_id, "agent")
    except Exception as exc:
        raise translate_error(exc) from exc

    async def events() -> AsyncIterator[str]:
        last_seen = 0
        while True:
            agent_events = [
                event
                for event in sorted(store.audit_events.values(), key=lambda item: item.created_at)
                if event.actor_id == agent_id or event.payload.get("agent_id") == agent_id
            ]
            for event in agent_events[last_seen:]:
                yield (
                    f"event: {event.event_type}\n"
                    f"data: {json.dumps(event.model_dump(mode='json'))}\n\n"
                )
            last_seen = len(agent_events)
            await asyncio.sleep(2)

    return StreamingResponse(events(), media_type="text/event-stream")


@router.post("/agents/{agent_id}/goals", response_model=Goal)
def create_goal(agent_id: str, data: GoalCreate, store: Store) -> Goal:
    try:
        return store.create_goal(agent_id, data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/agents/{agent_id}/goals", response_model=list[Goal])
def list_agent_goals(agent_id: str, store: Store) -> list[Goal]:
    try:
        store.get(store.agents, agent_id, "agent")
        return [goal for goal in store.goals.values() if goal.agent_id == agent_id]
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/goals/{goal_id}/plans", response_model=Plan)
def create_plan(goal_id: str, data: PlanCreate, store: Store) -> Plan:
    try:
        return store.create_plan(goal_id, data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/plans/{plan_id}", response_model=Plan)
def get_plan(plan_id: str, store: Store) -> Plan:
    try:
        return store.get(store.plans, plan_id, "plan")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/plans/{plan_id}/validate", response_model=Plan)
def validate_plan(plan_id: str, store: Store) -> Plan:
    try:
        return store.update_plan_status(plan_id, PlanStatus.VALIDATED)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/plans/{plan_id}/activate", response_model=Plan)
def activate_plan(plan_id: str, store: Store) -> Plan:
    try:
        return store.update_plan_status(plan_id, PlanStatus.ACTIVE)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/capabilities", response_model=list[Capability])
def list_capabilities(store: Store) -> list[Capability]:
    return list(store.capabilities.values())


@router.get("/capabilities/adapters")
def list_capability_adapters(store: Store) -> dict[str, list[str]]:
    return {"registered_adapters": store.capability_adapters.keys()}


@router.post("/capabilities", response_model=Capability)
def create_capability(data: CapabilityCreate, store: Store) -> Capability:
    try:
        return store.create_capability(data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/policy-sets", response_model=PolicySet)
def create_policy_set(
    data: PolicySetCreate,
    store: Store,
    organization_id: str = Query(default="org_demo"),
) -> PolicySet:
    try:
        return store.create_policy_set(organization_id, data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/policy/evaluate", response_model=PolicyEvaluation)
def evaluate_policy(data: PolicyEvaluationRequest, store: Store) -> PolicyEvaluation:
    try:
        return store.evaluate_policy(data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/actions/propose", response_model=Action)
def propose_action(data: ActionProposal, store: Store) -> Action:
    try:
        return store.create_action(data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/actions/{action_id}", response_model=Action)
def get_action(action_id: str, store: Store) -> Action:
    try:
        return store.get(store.actions, action_id, "action")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/actions/{action_id}/cancel", response_model=Action)
def cancel_action(action_id: str, store: Store) -> Action:
    try:
        return store.cancel_action(action_id)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/actions/{action_id}/verification", response_model=Verification)
def get_action_verification(action_id: str, store: Store) -> Verification:
    try:
        action = store.get(store.actions, action_id, "action")
        if action.verification_id is None:
            raise NotFoundError(f"verification not available for action: {action_id}")
        return store.get(store.verifications, action.verification_id, "verification")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/actions/{action_id}/verify", response_model=Action)
def verify_action(action_id: str, store: Store) -> Action:
    try:
        return store.verify_action(action_id)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/operations", response_model=list[Operation])
def list_operations(
    store: Store,
    agent_id: str | None = None,
    action_id: str | None = None,
    status: str | None = None,
) -> list[Operation]:
    operations = list(store.operations.values())
    if agent_id:
        operations = [operation for operation in operations if operation.agent_id == agent_id]
    if action_id:
        operations = [operation for operation in operations if operation.action_id == action_id]
    if status:
        operations = [operation for operation in operations if operation.status == status]
    return sorted(operations, key=lambda item: item.queued_at, reverse=True)


@router.get("/operations/{operation_id}", response_model=Operation)
def get_operation(operation_id: str, store: Store) -> Operation:
    try:
        return store.get(store.operations, operation_id, "operation")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/operations/run-next", response_model=Operation)
def run_next_operation(store: Store) -> Operation:
    try:
        operation = store.operation_service.run_next()
        if operation is None:
            raise NotFoundError("no queued or retrying operations")
        return operation
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/operations/{operation_id}/run", response_model=Operation)
def run_operation(operation_id: str, store: Store) -> Operation:
    try:
        return store.operation_service.run(operation_id)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/operations/worker/status")
def operation_worker_status(request: Request) -> dict:
    worker = getattr(request.app.state, "operation_worker", None)
    if worker is None:
        return {"enabled": False, "running": False}
    return {"enabled": True, **worker.stats.__dict__}


@router.get("/verification/strategies")
def list_verification_strategies(store: Store) -> dict[str, list[str]]:
    return {"registered_strategies": store.verification_strategies.methods()}


@router.get("/verifications", response_model=list[Verification])
def list_verifications(
    store: Store,
    status: str | None = None,
    method: str | None = None,
    agent_id: str | None = None,
    environment_id: str | None = None,
    action_id: str | None = None,
) -> list[Verification]:
    return store.list_verifications(
        status=status,
        method=method,
        agent_id=agent_id,
        environment_id=environment_id,
        action_id=action_id,
    )


@router.get("/verifications/{verification_id}", response_model=Verification)
def get_verification(verification_id: str, store: Store) -> Verification:
    try:
        return store.get(store.verifications, verification_id, "verification")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/verifications/{verification_id}/confirm", response_model=Verification)
def confirm_verification(
    verification_id: str, decision: VerificationDecision, store: Store
) -> Verification:
    try:
        return store.confirm_verification(
            verification_id,
            decision.decided_by,
            decision.reason,
            decision.evidence,
            decision.confidence,
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/verifications/{verification_id}/fail", response_model=Verification)
def fail_verification(
    verification_id: str, decision: VerificationDecision, store: Store
) -> Verification:
    try:
        return store.fail_verification(
            verification_id,
            decision.decided_by,
            decision.reason,
            decision.evidence,
            decision.confidence,
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/verifications/{verification_id}/mark-uncertain", response_model=Verification)
def mark_verification_uncertain(
    verification_id: str, decision: VerificationDecision, store: Store
) -> Verification:
    try:
        return store.mark_verification_uncertain(
            verification_id,
            decision.decided_by,
            decision.reason,
            decision.evidence,
            decision.confidence,
        )
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/approvals", response_model=list[Approval])
def list_approvals(store: Store, status: str | None = None) -> list[Approval]:
    approvals = list(store.approvals.values())
    if status:
        approvals = [approval for approval in approvals if approval.status == status]
    return approvals


@router.get("/approvals/{approval_id}", response_model=Approval)
def get_approval(approval_id: str, store: Store) -> Approval:
    try:
        return store.get(store.approvals, approval_id, "approval")
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/approvals/{approval_id}/approve", response_model=Approval)
def approve(approval_id: str, decision: ApprovalDecision, store: Store) -> Approval:
    try:
        return store.approve_action(approval_id, decision.decided_by, decision.reason)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/approvals/{approval_id}/reject", response_model=Approval)
def reject(approval_id: str, decision: ApprovalDecision, store: Store) -> Approval:
    try:
        return store.reject_action(approval_id, decision.decided_by, decision.reason)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.post("/memory", response_model=Memory)
def create_memory(data: MemoryCreate, store: Store) -> Memory:
    try:
        return store.create_memory(data)
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/agents/{agent_id}/memory", response_model=list[Memory])
def list_memory(agent_id: str, store: Store) -> list[Memory]:
    try:
        store.get(store.agents, agent_id, "agent")
        return [memory for memory in store.memories.values() if memory.agent_id == agent_id]
    except Exception as exc:
        raise translate_error(exc) from exc


@router.get("/audit", response_model=list[AuditEvent])
def list_audit_events(store: Store, environment_id: str | None = None) -> list[AuditEvent]:
    events = list(store.audit_events.values())
    if environment_id:
        events = [event for event in events if event.environment_id == environment_id]
    return sorted(events, key=lambda item: item.created_at, reverse=True)
