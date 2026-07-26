from collections import Counter
from datetime import UTC, datetime
from typing import TypeVar

from maggical.capabilities.dev_adapters import build_default_registry
from maggical.domain.enums import (
    ActionStatus,
    AgentStatus,
    ApprovalStatus,
    ConnectionStatus,
    DeploymentStatus,
    FactStatus,
    GoalStatus,
    PlanStatus,
    PolicyDecision,
    ProviderKind,
    RuntimeStatus,
)
from maggical.domain.schemas import (
    Action,
    Agent,
    AgentCreate,
    AgentDeployment,
    AgentDeploymentCreate,
    AgentPatch,
    Approval,
    AuditEvent,
    Capability,
    CityNeighborhoodCreate,
    CityIngestionRequest,
    CapabilityCreate,
    Entity,
    EntityCreate,
    Environment,
    EnvironmentCreate,
    Goal,
    GoalCreate,
    Memory,
    MemoryCreate,
    Observation,
    ObservationCreate,
    OperatorContext,
    OperatorDashboard,
    Organization,
    Overview,
    Plan,
    PlanCreate,
    PolicyEvaluation,
    PolicyEvaluationRequest,
    PolicyRule,
    PolicySet,
    PolicySetCreate,
    ProviderConnection,
    ProviderConnectionCreate,
    ProviderConnectionPatch,
    Source,
    SourceCreate,
    User,
    Verification,
    WorldAssertion,
    InvestmentScenarioCreate,
)
from maggical.platform.ids import IdFactory
from maggical.platform.database import SessionLocal
from maggical.platform.persistence import COLLECTIONS, PersistedCollection
from maggical.services.actions import ActionService
from maggical.services.city_intelligence import CityIntelligenceService
from maggical.services.approvals import ApprovalService
from maggical.services.memory import MemoryService
from maggical.services.observations import ObservationService
from maggical.services.operations import OperationService
from maggical.services.policies import PolicyService
from maggical.services.verification import VerificationService
from maggical.services.world_state import WorldStateService
from maggical.verification.strategies import build_default_verification_registry


T = TypeVar("T")


class NotFoundError(LookupError):
    pass


class ConflictError(ValueError):
    pass


class RuntimeStore:
    """SQLAlchemy-backed repository with dictionary-shaped collections for the API layer."""

    def __init__(self) -> None:
        self.ids = IdFactory()
        for name, (record_type, schema_type) in COLLECTIONS.items():
            setattr(self, name, PersistedCollection(SessionLocal, record_type, schema_type))
        for collection_name in COLLECTIONS:
            for item_id in getattr(self, collection_name):
                self.ids.observe(item_id)
        self.observation_service = ObservationService(self)
        self.world_state_service = WorldStateService(self)
        self.policy_service = PolicyService(self)
        self.operation_service = OperationService(self)
        self.action_service = ActionService(self)
        self.approval_service = ApprovalService(self)
        self.verification_service = VerificationService(self)
        self.memory_service = MemoryService(self)
        self.city_intelligence_service = CityIntelligenceService(self)
        self.conflict_error = ConflictError
        self.capability_adapters = build_default_registry()
        from maggical.capabilities.city_adapters import (
            CityContextQueryAdapter,
            FinanceScenarioSimulationAdapter,
        )

        self.capability_adapters.register(CityContextQueryAdapter(self))
        self.capability_adapters.register(FinanceScenarioSimulationAdapter(self))
        self.verification_strategies = build_default_verification_registry()

    def seed(self) -> None:
        if "org_demo" in self.organizations:
            if "prv_demo_llm" not in self.provider_connections and "usr_ops" in self.users:
                self.provider_connections["prv_demo_llm"] = ProviderConnection(
                    id="prv_demo_llm",
                    organization_id="org_demo",
                    name="Demo LLM Provider",
                    kind=ProviderKind.LLM,
                    provider="openai_compatible",
                    credential_ref="secret://maggical/demo/openai-compatible",
                    default_model="operator-choice",
                    allowed_models=["operator-choice", "gpt-5"],
                    created_by="usr_ops",
                )
            self._ensure_jerusalem_city_intelligence()
            return

        org = Organization(id="org_demo", name="Maggical Demo")
        self.organizations[org.id] = org
        user = User(
            id="usr_ops",
            organization_id=org.id,
            email="ops@maggical.local",
            name="Operations Owner",
            roles=["owner", "approver"],
        )
        self.users[user.id] = user
        provider_connection = ProviderConnection(
            id="prv_demo_llm",
            organization_id=org.id,
            name="Demo LLM Provider",
            kind=ProviderKind.LLM,
            provider="openai_compatible",
            credential_ref="secret://maggical/demo/openai-compatible",
            default_model="operator-choice",
            allowed_models=["operator-choice", "gpt-5"],
            created_by=user.id,
        )
        self.provider_connections[provider_connection.id] = provider_connection

        env = Environment(
            id="env_master_jlm",
            organization_id=org.id,
            name="Master Jerusalem",
            type="city",
            timezone="Asia/Jerusalem",
            coordinate_system="EPSG:4326",
            ontology_version="world.v1",
            geometry={
                "type": "Polygon",
                "coordinates": [
                    [
                        [35.16, 31.72],
                        [35.27, 31.72],
                        [35.27, 31.84],
                        [35.16, 31.84],
                        [35.16, 31.72],
                    ]
                ],
            },
        )
        self.environments[env.id] = env

        road = Entity(
            id="ent_road_001",
            environment_id=env.id,
            type="infrastructure.road",
            geometry={"type": "Point", "coordinates": [35.2137, 31.7683]},
            attributes={"name": "Yafo Street", "jurisdiction": "municipal"},
        )
        self.entities[road.id] = road

        source = Source(
            id="src_municipality",
            environment_id=env.id,
            name="Jerusalem Municipal Operations Feed",
            type="municipal_api",
            reliability=0.88,
            last_seen_at=datetime.now(UTC),
        )
        self.sources[source.id] = source

        neighborhoods = [
            ("Rehavia", "JLM_REHAVIA", [35.213, 31.778]),
            ("Katamon", "JLM_KATAMON", [35.213, 31.761]),
            ("City Center", "JLM_CITY_CENTER", [35.216, 31.781]),
        ]
        for name, code, coordinates in neighborhoods:
            neighborhood = self.city_intelligence_service.create_neighborhood(
                CityNeighborhoodCreate(
                    environment_id=env.id,
                    canonical_name=name,
                    code=code,
                    geometry={"type": "Point", "coordinates": coordinates},
                )
            )

        self.city_intelligence_service.ingest(
            CityIngestionRequest(
                source_id=source.id,
                idempotency_key="seed-jerusalem-city-metrics-v1",
                records=[
                    {
                        "neighborhood_id": neighborhood.id,
                        "metric": "market.annual_growth_rate",
                        "value": growth,
                        "unit": "ratio",
                        "confidence": 0.78,
                    }
                    for neighborhood, growth in zip(
                        self.city_intelligence_service.list_neighborhoods(env.id),
                        [0.035, 0.042, 0.028],
                        strict=True,
                    )
                ],
            )
        )

        cap_route = Capability(
            id="cap_route_update",
            key="route.update",
            name="Update delivery route",
            description="Dispatches a route adjustment to an external logistics provider.",
            input_schema={"type": "object", "required": ["route_id", "detour"]},
            output_schema={"type": "object", "required": ["receipt_id"]},
            risk_class="medium",
            geographic_availability=[env.id],
            cost_model={"unit": "runtime_work_unit", "base": 4},
            verification_method="provider_confirmation",
        )
        cap_query = Capability(
            id="cap_traffic_query",
            key="traffic.query",
            name="Query traffic context",
            description="Reads traffic and road disruption context for an area.",
            risk_class="low",
            geographic_availability=[env.id],
            verification_method="subsequent_observation",
        )
        self.capabilities[cap_route.id] = cap_route
        self.capabilities[cap_query.id] = cap_query
        self.capabilities["cap_city_context_query"] = Capability(
            id="cap_city_context_query",
            key="city.context.query",
            name="Query Jerusalem city context",
            description="Returns evidence-backed, current neighborhood context for an agent.",
            risk_class="low",
            geographic_availability=[env.id],
            verification_method="provider_confirmation",
        )
        self.capabilities["cap_finance_scenario_simulate"] = Capability(
            id="cap_finance_scenario_simulate",
            key="finance.scenario.simulate",
            name="Simulate investment scenario",
            description="Runs a versioned deterministic financial scenario over a city context snapshot.",
            risk_class="medium",
            geographic_availability=[env.id],
            verification_method="provider_confirmation",
        )

        policy = PolicySet(
            id="pol_default",
            organization_id=org.id,
            name="Default governed operations policy",
            version="1.0",
            rules=[
                PolicyRule(
                    id="high_risk_requires_approval",
                    effect=PolicyDecision.REQUIRE_APPROVAL,
                    description="High-risk or medium-risk physical actions require a human decision.",
                    expression="action.risk_class in ['medium', 'high']",
                ),
                PolicyRule(
                    id="spending_limit",
                    effect=PolicyDecision.REQUIRE_APPROVAL,
                    description="Actions above 5000 require approval.",
                    expression="action.estimated_cost > 5000",
                ),
            ],
        )
        self.policy_sets[policy.id] = policy

        agent = Agent(
            id="agt_infra_jlm",
            organization_id=org.id,
            name="Jerusalem Infrastructure Agent",
            environment_id=env.id,
            status=AgentStatus.RUNNING,
            autonomy="approval_required",
            model_provider="external",
            owner_id=user.id,
            policy_set_id=policy.id,
            capability_ids=[
                cap_route.id,
                cap_query.id,
                "cap_city_context_query",
                "cap_finance_scenario_simulate",
            ],
            description="Maintains operational continuity during city infrastructure disruptions.",
        )
        self.agents[agent.id] = agent

        goal = Goal(
            id="goal_delivery_continuity",
            agent_id=agent.id,
            environment_id=env.id,
            objective="Keep delivery routes operational during infrastructure disruptions",
            success_conditions=[{"type": "route.delay_reduced", "target": "under_15_minutes"}],
            priority=80,
        )
        self.goals[goal.id] = goal

        assertion = WorldAssertion(
            id="wst_road_status",
            environment_id=env.id,
            entity_id=road.id,
            predicate="road.status",
            value={"status": "normal", "source": source.id},
            status=FactStatus.CONFIRMED,
            confidence=0.88,
        )
        self.world_assertions[assertion.id] = assertion

        self.record_audit(
            organization_id=org.id,
            environment_id=env.id,
            actor_id="system",
            event_type="runtime.seeded",
            subject_type="environment",
            subject_id=env.id,
            payload={"reference_workflow": "jerusalem_infrastructure_disruption"},
        )
        self._ensure_jerusalem_city_intelligence()

    def _ensure_jerusalem_city_intelligence(self) -> None:
        """Backfill additive demo city intelligence for existing local databases."""
        env = self.environments.get("env_master_jlm")
        source = self.sources.get("src_municipality")
        if env is None or source is None:
            return
        if not self.city_intelligence_service.list_neighborhoods(env.id):
            for name, code, coordinates in [
                ("Rehavia", "JLM_REHAVIA", [35.213, 31.778]),
                ("Katamon", "JLM_KATAMON", [35.213, 31.761]),
                ("City Center", "JLM_CITY_CENTER", [35.216, 31.781]),
            ]:
                self.city_intelligence_service.create_neighborhood(
                    CityNeighborhoodCreate(
                        environment_id=env.id,
                        canonical_name=name,
                        code=code,
                        geometry={"type": "Point", "coordinates": coordinates},
                    )
                )
        if not self.city_ingestion_batches:
            self.city_intelligence_service.ingest(
                CityIngestionRequest(
                    source_id=source.id,
                    idempotency_key="seed-jerusalem-city-metrics-v1",
                    records=[
                        {
                            "neighborhood_id": neighborhood.id,
                            "metric": "market.annual_growth_rate",
                            "value": growth,
                            "unit": "ratio",
                            "confidence": 0.78,
                        }
                        for neighborhood, growth in zip(
                            self.city_intelligence_service.list_neighborhoods(env.id),
                            [0.035, 0.042, 0.028],
                            strict=True,
                        )
                    ],
                )
            )
        capabilities = {
            "city.context.query": Capability(
                id="cap_city_context_query",
                key="city.context.query",
                name="Query Jerusalem city context",
                description="Returns evidence-backed, current neighborhood context for an agent.",
                risk_class="low",
                geographic_availability=[env.id],
                verification_method="provider_confirmation",
            ),
            "finance.scenario.simulate": Capability(
                id="cap_finance_scenario_simulate",
                key="finance.scenario.simulate",
                name="Simulate investment scenario",
                description="Runs a versioned deterministic financial scenario over a city context snapshot.",
                risk_class="medium",
                geographic_availability=[env.id],
                verification_method="provider_confirmation",
            ),
        }
        for key, capability in capabilities.items():
            if not any(item.key == key for item in self.capabilities.values()):
                self.capabilities[capability.id] = capability
        agent = self.agents.get("agt_infra_jlm")
        if agent:
            capability_ids = list(agent.capability_ids)
            for capability in capabilities.values():
                if capability.id not in capability_ids:
                    capability_ids.append(capability.id)
            if capability_ids != agent.capability_ids:
                self.agents[agent.id] = agent.model_copy(
                    update={"capability_ids": capability_ids, "updated_at": datetime.now(UTC)}
                )

    def get(self, collection: dict[str, T], item_id: str, name: str) -> T:
        try:
            return collection[item_id]
        except KeyError as exc:
            raise NotFoundError(f"{name} not found: {item_id}") from exc

    def record_audit(
        self,
        organization_id: str,
        event_type: str,
        subject_type: str,
        subject_id: str,
        payload: dict,
        environment_id: str | None = None,
        actor_id: str | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            id=self.ids.next("aud"),
            organization_id=organization_id,
            environment_id=environment_id,
            actor_id=actor_id,
            event_type=event_type,
            subject_type=subject_type,
            subject_id=subject_id,
            payload=payload,
        )
        self.audit_events[event.id] = event
        return event

    def create_provider_connection(
        self,
        organization_id: str,
        data: ProviderConnectionCreate,
        created_by: str | None = None,
    ) -> ProviderConnection:
        self.get(self.organizations, organization_id, "organization")
        if created_by is not None:
            user = self.get(self.users, created_by, "user")
            if user.organization_id != organization_id:
                raise ConflictError("provider connection creator must belong to organization")
        connection = ProviderConnection(
            id=self.ids.next("prv"),
            organization_id=organization_id,
            created_by=created_by,
            **data.model_dump(),
        )
        self.provider_connections[connection.id] = connection
        self.record_audit(
            organization_id=organization_id,
            actor_id=created_by,
            event_type="provider_connection.created",
            subject_type="provider_connection",
            subject_id=connection.id,
            payload=connection.model_dump(mode="json"),
        )
        return connection

    def list_provider_connections(
        self,
        organization_id: str | None = None,
        kind: str | None = None,
        status: str | None = None,
    ) -> list[ProviderConnection]:
        connections = list(self.provider_connections.values())
        if organization_id:
            connections = [
                connection
                for connection in connections
                if connection.organization_id == organization_id
            ]
        if kind:
            connections = [connection for connection in connections if connection.kind == kind]
        if status:
            connections = [connection for connection in connections if connection.status == status]
        return sorted(connections, key=lambda item: item.updated_at, reverse=True)

    def patch_provider_connection(
        self, connection_id: str, patch: ProviderConnectionPatch
    ) -> ProviderConnection:
        connection = self.get(self.provider_connections, connection_id, "provider connection")
        updated = connection.model_copy(
            update=patch.model_dump(exclude_none=True) | {"updated_at": datetime.now(UTC)}
        )
        self.provider_connections[connection.id] = updated
        self.record_audit(
            organization_id=updated.organization_id,
            actor_id=updated.created_by,
            event_type="provider_connection.updated",
            subject_type="provider_connection",
            subject_id=updated.id,
            payload=patch.model_dump(exclude_none=True, mode="json"),
        )
        return updated

    def provider_connection_health(self, connection_id: str) -> dict:
        connection = self.get(self.provider_connections, connection_id, "provider connection")
        return {
            "provider_connection_id": connection.id,
            "kind": connection.kind,
            "provider": connection.provider,
            "status": connection.status,
            "healthy": connection.status == ConnectionStatus.CONNECTED,
            "last_checked_at": connection.last_checked_at,
        }

    def create_agent_deployment(
        self, agent_id: str, data: AgentDeploymentCreate
    ) -> AgentDeployment:
        agent = self.get(self.agents, agent_id, "agent")
        connection = self.get(
            self.provider_connections, data.provider_connection_id, "provider connection"
        )
        if connection.organization_id != agent.organization_id:
            raise ConflictError("provider connection must belong to agent organization")
        if connection.kind != ProviderKind.LLM:
            raise ConflictError("agent deployments require an LLM provider connection")
        if connection.status != ConnectionStatus.CONNECTED:
            raise ConflictError("provider connection must be connected before deployment")
        self.get(self.users, data.deployed_by, "user")

        model = data.model or connection.default_model
        if not model:
            raise ConflictError("deployment requires a model or provider default_model")
        if connection.allowed_models and model not in connection.allowed_models:
            raise ConflictError(f"model is not allowed for provider connection: {model}")

        now = datetime.now(UTC)
        for deployment in self.agent_deployments.values():
            if deployment.agent_id == agent.id and deployment.status == DeploymentStatus.ACTIVE:
                self.agent_deployments[deployment.id] = deployment.model_copy(
                    update={"status": DeploymentStatus.PAUSED, "updated_at": now}
                )

        deployment = AgentDeployment(
            id=self.ids.next("dep"),
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            agent_id=agent.id,
            model=model,
            **data.model_dump(exclude={"model"}),
        )
        self.agent_deployments[deployment.id] = deployment

        updated_agent = agent.model_copy(
            update={
                "status": AgentStatus.RUNNING,
                "model_provider": connection.id,
                "updated_at": now,
            }
        )
        self.agents[agent.id] = updated_agent
        self.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=data.deployed_by,
            event_type="agent.deployed",
            subject_type="agent_deployment",
            subject_id=deployment.id,
            payload=deployment.model_dump(mode="json"),
        )
        return deployment

    def list_agent_deployments(
        self,
        agent_id: str | None = None,
        environment_id: str | None = None,
        organization_id: str | None = None,
        status: str | None = None,
    ) -> list[AgentDeployment]:
        deployments = list(self.agent_deployments.values())
        if organization_id:
            deployments = [
                deployment
                for deployment in deployments
                if deployment.organization_id == organization_id
            ]
        if agent_id:
            deployments = [deployment for deployment in deployments if deployment.agent_id == agent_id]
        if environment_id:
            deployments = [
                deployment
                for deployment in deployments
                if deployment.environment_id == environment_id
            ]
        if status:
            deployments = [deployment for deployment in deployments if deployment.status == status]
        return sorted(deployments, key=lambda item: item.updated_at, reverse=True)

    def update_agent_deployment_status(
        self, deployment_id: str, status: DeploymentStatus, event_type: str
    ) -> AgentDeployment:
        deployment = self.get(self.agent_deployments, deployment_id, "agent deployment")
        agent = self.get(self.agents, deployment.agent_id, "agent")
        updated = deployment.model_copy(
            update={"status": status, "updated_at": datetime.now(UTC)}
        )
        self.agent_deployments[deployment.id] = updated

        agent_status = {
            DeploymentStatus.ACTIVE: AgentStatus.RUNNING,
            DeploymentStatus.PAUSED: AgentStatus.PAUSED,
            DeploymentStatus.FAILED: AgentStatus.DEGRADED,
            DeploymentStatus.TERMINATED: AgentStatus.TERMINATED,
        }[status]
        self.agents[agent.id] = agent.model_copy(
            update={"status": agent_status, "updated_at": datetime.now(UTC)}
        )
        self.record_audit(
            organization_id=deployment.organization_id,
            environment_id=deployment.environment_id,
            actor_id=deployment.deployed_by,
            event_type=event_type,
            subject_type="agent_deployment",
            subject_id=deployment.id,
            payload=updated.model_dump(mode="json"),
        )
        return updated

    def operator_dashboard(self, context: OperatorContext) -> OperatorDashboard:
        agents = [
            agent for agent in self.agents.values() if agent.organization_id == context.organization_id
        ]
        agent_ids = {agent.id for agent in agents}
        environment_ids = {agent.environment_id for agent in agents}
        operations = [
            operation
            for operation in self.operations.values()
            if operation.agent_id in agent_ids
            and operation.status in {"queued", "running", "retrying", "verification_pending"}
        ]
        approvals = [
            approval
            for approval in self.approvals.values()
            if approval.agent_id in agent_ids and approval.status == ApprovalStatus.PENDING
        ]
        verifications = [
            verification
            for verification in self.verifications.values()
            if verification.status == "pending"
            and self.actions.get(verification.action_id) is not None
            and self.actions[verification.action_id].agent_id in agent_ids
        ]
        audit_events = [
            event
            for event in self.audit_events.values()
            if event.organization_id == context.organization_id
            and (event.environment_id is None or event.environment_id in environment_ids)
        ]
        return OperatorDashboard(
            context=context,
            overview=self.overview(),
            provider_connections=self.list_provider_connections(context.organization_id),
            deployments=self.list_agent_deployments(organization_id=context.organization_id),
            agents=sorted(agents, key=lambda item: item.updated_at, reverse=True),
            pending_approvals=sorted(approvals, key=lambda item: item.created_at, reverse=True),
            pending_verifications=sorted(verifications, key=lambda item: item.updated_at, reverse=True),
            active_operations=sorted(operations, key=lambda item: item.updated_at, reverse=True),
            recent_audit_events=sorted(
                audit_events, key=lambda item: item.created_at, reverse=True
            )[:20],
        )

    def overview(self) -> Overview:
        action_counts = Counter(action.status for action in self.actions.values())
        operation_counts = Counter(operation.status for operation in self.operations.values())
        return Overview(
            runtime_status=RuntimeStatus.ACTIVE,
            organizations=len(self.organizations),
            environments=len(self.environments),
            agents=len(self.agents),
            running_agents=sum(agent.status == AgentStatus.RUNNING for agent in self.agents.values()),
            pending_approvals=sum(
                approval.status == ApprovalStatus.PENDING for approval in self.approvals.values()
            ),
            actions_by_status=dict(action_counts),
            operations_by_status=dict(operation_counts),
            degraded_systems=[],
        )

    def create_environment(self, organization_id: str, data: EnvironmentCreate) -> Environment:
        self.get(self.organizations, organization_id, "organization")
        environment = Environment(
            id=self.ids.next("env"),
            organization_id=organization_id,
            **data.model_dump(),
        )
        self.environments[environment.id] = environment
        self.record_audit(
            organization_id=organization_id,
            environment_id=environment.id,
            event_type="environment.created",
            subject_type="environment",
            subject_id=environment.id,
            payload=environment.model_dump(mode="json"),
        )
        return environment

    def create_entity(self, data: EntityCreate) -> Entity:
        environment = self.get(self.environments, data.environment_id, "environment")
        entity = Entity(id=self.ids.next("ent"), **data.model_dump())
        self.entities[entity.id] = entity
        self.record_audit(
            organization_id=environment.organization_id,
            environment_id=environment.id,
            event_type="entity.created",
            subject_type="entity",
            subject_id=entity.id,
            payload=entity.model_dump(mode="json"),
        )
        return entity

    def create_source(self, data: SourceCreate) -> Source:
        environment = self.get(self.environments, data.environment_id, "environment")
        source = Source(id=self.ids.next("src"), **data.model_dump())
        self.sources[source.id] = source
        self.record_audit(
            organization_id=environment.organization_id,
            environment_id=environment.id,
            event_type="source.created",
            subject_type="source",
            subject_id=source.id,
            payload=source.model_dump(mode="json"),
        )
        return source

    def create_observation(self, data: ObservationCreate) -> Observation:
        return self.observation_service.ingest(data)

    def create_city_neighborhood(self, data: CityNeighborhoodCreate):
        return self.city_intelligence_service.create_neighborhood(data)

    def ingest_city_metrics(self, data: CityIngestionRequest):
        return self.city_intelligence_service.ingest(data)

    def city_neighborhood_context(self, neighborhood_id: str):
        return self.city_intelligence_service.neighborhood_context(neighborhood_id)

    def create_investment_scenario(self, data: InvestmentScenarioCreate):
        return self.city_intelligence_service.create_scenario(data)

    def create_agent(self, organization_id: str, data: AgentCreate) -> Agent:
        self.get(self.organizations, organization_id, "organization")
        self.get(self.environments, data.environment_id, "environment")
        agent = Agent(id=self.ids.next("agt"), organization_id=organization_id, **data.model_dump())
        self.agents[agent.id] = agent
        self.record_audit(
            organization_id=organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.owner_id,
            event_type="agent.registered",
            subject_type="agent",
            subject_id=agent.id,
            payload=agent.model_dump(mode="json"),
        )
        return agent

    def patch_agent(self, agent_id: str, patch: AgentPatch) -> Agent:
        agent = self.get(self.agents, agent_id, "agent")
        updated = agent.model_copy(update=patch.model_dump(exclude_none=True) | {"updated_at": datetime.now(UTC)})
        self.agents[agent.id] = updated
        self.record_audit(
            organization_id=updated.organization_id,
            environment_id=updated.environment_id,
            actor_id=updated.owner_id,
            event_type="agent.updated",
            subject_type="agent",
            subject_id=updated.id,
            payload=patch.model_dump(exclude_none=True, mode="json"),
        )
        return updated

    def set_agent_status(self, agent_id: str, status: AgentStatus, event_type: str) -> Agent:
        agent = self.patch_agent(agent_id, AgentPatch(status=status))
        self.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.owner_id,
            event_type=event_type,
            subject_type="agent",
            subject_id=agent.id,
            payload={"status": status},
        )
        return agent

    def create_goal(self, agent_id: str, data: GoalCreate) -> Goal:
        agent = self.get(self.agents, agent_id, "agent")
        goal = Goal(
            id=self.ids.next("goal"),
            agent_id=agent.id,
            environment_id=agent.environment_id,
            **data.model_dump(),
        )
        self.goals[goal.id] = goal
        self.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.id,
            event_type="goal.created",
            subject_type="goal",
            subject_id=goal.id,
            payload=goal.model_dump(mode="json"),
        )
        return goal

    def create_plan(self, goal_id: str, data: PlanCreate) -> Plan:
        goal = self.get(self.goals, goal_id, "goal")
        agent = self.get(self.agents, data.agent_id, "agent")
        if goal.agent_id != agent.id:
            raise ConflictError("plan agent_id must match goal agent_id")
        current_versions = [plan.version for plan in self.plans.values() if plan.goal_id == goal_id]
        plan = Plan(
            id=self.ids.next("plan"),
            goal_id=goal.id,
            version=max(current_versions, default=0) + 1,
            **data.model_dump(),
        )
        self.plans[plan.id] = plan
        self.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.id,
            event_type="plan.proposed",
            subject_type="plan",
            subject_id=plan.id,
            payload=plan.model_dump(mode="json"),
        )
        return plan

    def update_plan_status(self, plan_id: str, status: PlanStatus) -> Plan:
        plan = self.get(self.plans, plan_id, "plan")
        agent = self.get(self.agents, plan.agent_id, "agent")
        updated = plan.model_copy(update={"status": status, "updated_at": datetime.now(UTC)})
        self.plans[plan.id] = updated
        self.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.id,
            event_type=f"plan.{status}",
            subject_type="plan",
            subject_id=plan.id,
            payload={"status": status},
        )
        return updated

    def create_capability(self, data: CapabilityCreate) -> Capability:
        if any(capability.key == data.key for capability in self.capabilities.values()):
            raise ConflictError(f"capability key already exists: {data.key}")
        capability = Capability(id=self.ids.next("cap"), **data.model_dump())
        self.capabilities[capability.id] = capability
        self.record_audit(
            organization_id="org_demo",
            event_type="capability.registered",
            subject_type="capability",
            subject_id=capability.id,
            payload=capability.model_dump(mode="json"),
        )
        return capability

    def create_policy_set(self, organization_id: str, data: PolicySetCreate) -> PolicySet:
        self.get(self.organizations, organization_id, "organization")
        policy_set = PolicySet(
            id=self.ids.next("pol"),
            organization_id=organization_id,
            **data.model_dump(),
        )
        self.policy_sets[policy_set.id] = policy_set
        self.record_audit(
            organization_id=organization_id,
            event_type="policy_set.created",
            subject_type="policy_set",
            subject_id=policy_set.id,
            payload=policy_set.model_dump(mode="json"),
        )
        return policy_set

    def evaluate_policy(
        self, data: PolicyEvaluationRequest, action_id: str | None = None
    ) -> PolicyEvaluation:
        return self.policy_service.evaluate(data, action_id)

    def find_capability_by_key(self, key: str) -> Capability:
        for capability in self.capabilities.values():
            if capability.key == key:
                return capability
        raise NotFoundError(f"capability not found: {key}")

    def create_action(self, proposal) -> Action:
        return self.action_service.propose(proposal)

    def create_approval(self, action: Action, evaluation: PolicyEvaluation) -> Approval:
        return self.approval_service.request(action, evaluation)

    def approve_action(self, approval_id: str, decided_by: str, reason: str) -> Approval:
        return self.approval_service.approve(approval_id, decided_by, reason)

    def reject_action(self, approval_id: str, decided_by: str, reason: str) -> Approval:
        return self.approval_service.reject(approval_id, decided_by, reason)

    def dispatch_action(self, action_id: str) -> Action:
        return self.action_service.dispatch(action_id)

    def verify_action(self, action_id: str) -> Action:
        return self.verification_service.verify_action(action_id)

    def list_verifications(
        self,
        status: str | None = None,
        method: str | None = None,
        agent_id: str | None = None,
        environment_id: str | None = None,
        action_id: str | None = None,
    ) -> list[Verification]:
        return self.verification_service.list_verifications(
            status=status,
            method=method,
            agent_id=agent_id,
            environment_id=environment_id,
            action_id=action_id,
        )

    def confirm_verification(
        self,
        verification_id: str,
        decided_by: str,
        reason: str,
        evidence: dict,
        confidence: float,
    ) -> Verification:
        return self.verification_service.confirm(
            verification_id, decided_by, reason, evidence, confidence
        )

    def fail_verification(
        self,
        verification_id: str,
        decided_by: str,
        reason: str,
        evidence: dict,
        confidence: float,
    ) -> Verification:
        return self.verification_service.fail(
            verification_id, decided_by, reason, evidence, confidence
        )

    def mark_verification_uncertain(
        self,
        verification_id: str,
        decided_by: str,
        reason: str,
        evidence: dict,
        confidence: float,
    ) -> Verification:
        return self.verification_service.mark_uncertain(
            verification_id, decided_by, reason, evidence, confidence
        )

    def create_memory(self, data: MemoryCreate) -> Memory:
        return self.memory_service.create(data)

    def agent_state(self, agent_id: str) -> dict:
        agent = self.get(self.agents, agent_id, "agent")
        environment = self.get(self.environments, agent.environment_id, "environment")
        goals = [goal for goal in self.goals.values() if goal.agent_id == agent_id]
        plans = [plan for plan in self.plans.values() if plan.agent_id == agent_id]
        active_plan = next((plan for plan in plans if plan.status == PlanStatus.ACTIVE), None)
        actions = [action for action in self.actions.values() if action.agent_id == agent_id]
        operations = [
            operation for operation in self.operations.values() if operation.agent_id == agent_id
        ]
        approvals = [
            approval
            for approval in self.approvals.values()
            if approval.agent_id == agent_id and approval.status == ApprovalStatus.PENDING
        ]
        memories = [memory for memory in self.memories.values() if memory.agent_id == agent_id]
        capabilities = [
            capability
            for capability in self.capabilities.values()
            if capability.id in agent.capability_ids or capability.key in agent.capability_ids
        ]
        world = [
            assertion
            for assertion in self.world_assertions.values()
            if assertion.environment_id == agent.environment_id
        ]
        return {
            "agent": agent,
            "environment": environment,
            "goals": goals,
            "world": world,
            "active_plan": active_plan,
            "recent_actions": sorted(actions, key=lambda item: item.created_at, reverse=True)[:10],
            "recent_operations": sorted(
                operations, key=lambda item: item.queued_at, reverse=True
            )[:10],
            "pending_approvals": approvals,
            "memories": sorted(memories, key=lambda item: item.created_at, reverse=True)[:10],
            "capabilities": capabilities,
        }

    def cancel_action(self, action_id: str) -> Action:
        action = self.get(self.actions, action_id, "action")
        if action.status in {ActionStatus.SUCCEEDED, ActionStatus.FAILED, ActionStatus.CANCELED}:
            raise ConflictError("terminal actions cannot be canceled")
        canceled = action.model_copy(update={"status": ActionStatus.CANCELED, "updated_at": datetime.now(UTC)})
        self.actions[action.id] = canceled
        agent = self.get(self.agents, action.agent_id, "agent")
        self.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.id,
            event_type="action.canceled",
            subject_type="action",
            subject_id=action.id,
            payload={},
        )
        return canceled

    def source_health(self, source_id: str) -> dict:
        source = self.get(self.sources, source_id, "source")
        return {
            "source_id": source.id,
            "status": source.status,
            "reliability": source.reliability,
            "last_seen_at": source.last_seen_at,
            "healthy": source.status == RuntimeStatus.ACTIVE,
        }

    def list_environment_entities(self, environment_id: str, entity_types: list[str] | None = None) -> list[Entity]:
        return self.world_state_service.list_entities(environment_id, entity_types)

    def list_world_state(self, environment_id: str) -> list[WorldAssertion]:
        return self.world_state_service.list_state(environment_id)

    def list_environment_changes(self, environment_id: str) -> list[AuditEvent]:
        return self.world_state_service.list_changes(environment_id)

    def complete_goal_if_impact_verified(self, goal_id: str) -> Goal:
        goal = self.get(self.goals, goal_id, "goal")
        goal_actions = [
            action
            for action in self.actions.values()
            if action.goal_id == goal.id and action.status == ActionStatus.SUCCEEDED
        ]
        if not goal_actions:
            return goal
        updated = goal.model_copy(
            update={"status": GoalStatus.COMPLETED, "progress": 1.0, "updated_at": datetime.now(UTC)}
        )
        self.goals[goal.id] = updated
        return updated
