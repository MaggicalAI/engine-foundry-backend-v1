from fastapi.testclient import TestClient

from maggical.app import create_app
from maggical.domain.schemas import Organization
from maggical.platform.dependencies import get_store
from maggical.platform.worker import OperationWorker


def test_operator_console_is_served() -> None:
    client = TestClient(create_app())

    console = client.get("/console")
    script = client.get("/console/assets/console.js")

    assert console.status_code == 200
    assert "Operator Console" in console.text
    assert script.status_code == 200
    assert "loadConsole" in script.text


def test_pending_verification_can_be_listed_filtered_and_confirmed() -> None:
    client = TestClient(create_app())
    action = client.post(
        "/v1/actions/propose",
        json={
            "agent_id": "agt_infra_jlm",
            "goal_id": "goal_delivery_continuity",
            "capability": "traffic.query",
            "input": {"area": "manual-confirmation"},
            "expected_outcome": {
                "type": "traffic_context_returned.manual",
                "requires_followup_observation": True,
            },
            "idempotency_key": "traffic-context-manual-confirmation",
        },
    )
    assert action.status_code == 200

    run = client.post(f"/v1/operations/{action.json()['operation_id']}/run")
    assert run.status_code == 200
    assert run.json()["status"] == "verification_pending"

    pending_action = client.get(f"/v1/actions/{action.json()['id']}")
    assert pending_action.status_code == 200
    verification_id = pending_action.json()["verification_id"]
    assert verification_id

    queue = client.get(
        "/v1/verifications",
        params={
            "status": "pending",
            "method": "subsequent_observation",
            "agent_id": "agt_infra_jlm",
            "environment_id": "env_master_jlm",
        },
    )
    assert queue.status_code == 200
    assert any(item["id"] == verification_id for item in queue.json())

    confirmed = client.post(
        f"/v1/verifications/{verification_id}/confirm",
        json={
            "decided_by": "usr_ops",
            "reason": "Operator saw municipal confirmation.",
            "evidence": {"source": "operator_console"},
            "confidence": 0.98,
        },
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "verified"
    assert confirmed.json()["evidence"]["manual_decision"]["decided_by"] == "usr_ops"

    completed_action = client.get(f"/v1/actions/{action.json()['id']}")
    assert completed_action.status_code == 200
    assert completed_action.json()["status"] == "succeeded"

    operation = client.get(f"/v1/operations/{action.json()['operation_id']}")
    assert operation.status_code == 200
    assert operation.json()["status"] == "succeeded"

    stale_decision = client.post(
        f"/v1/verifications/{verification_id}/confirm",
        json={"decided_by": "usr_ops", "reason": "Duplicate decision."},
    )
    assert stale_decision.status_code == 409


def test_pending_verification_can_be_marked_uncertain() -> None:
    client = TestClient(create_app())
    action = client.post(
        "/v1/actions/propose",
        json={
            "agent_id": "agt_infra_jlm",
            "goal_id": "goal_delivery_continuity",
            "capability": "traffic.query",
            "input": {"area": "manual-uncertain"},
            "expected_outcome": {
                "type": "traffic_context_returned.uncertain",
                "requires_followup_observation": True,
            },
            "idempotency_key": "traffic-context-manual-uncertain",
        },
    )
    assert action.status_code == 200
    run = client.post(f"/v1/operations/{action.json()['operation_id']}/run")
    assert run.status_code == 200

    pending_action = client.get(f"/v1/actions/{action.json()['id']}")
    verification_id = pending_action.json()["verification_id"]

    uncertain = client.post(
        f"/v1/verifications/{verification_id}/mark-uncertain",
        json={
            "decided_by": "usr_ops",
            "reason": "Evidence sources disagree.",
            "evidence": {"source": "manual_review"},
            "confidence": 0.6,
        },
    )
    assert uncertain.status_code == 200
    assert uncertain.json()["status"] == "uncertain"

    action_status = client.get(f"/v1/actions/{action.json()['id']}")
    operation = client.get(f"/v1/operations/{action.json()['operation_id']}")
    assert action_status.json()["status"] == "uncertain"
    assert operation.json()["status"] == "uncertain"


def test_human_confirmation_verification_can_fail_action_and_operation() -> None:
    client = TestClient(create_app())
    store = get_store()
    capability = store.find_capability_by_key("traffic.query")
    original_capability = capability
    store.capabilities[capability.id] = capability.model_copy(
        update={"verification_method": "human_confirmation"}
    )
    try:
        action = client.post(
            "/v1/actions/propose",
            json={
                "agent_id": "agt_infra_jlm",
                "goal_id": "goal_delivery_continuity",
                "capability": "traffic.query",
                "input": {"area": "human-confirmation"},
                "expected_outcome": {"type": "traffic_context_returned"},
                "idempotency_key": "traffic-context-human-confirmation",
            },
        )
        assert action.status_code == 200

        run = client.post(f"/v1/operations/{action.json()['operation_id']}/run")
        assert run.status_code == 200
        assert run.json()["status"] == "verification_pending"

        pending_action = client.get(f"/v1/actions/{action.json()['id']}")
        verification_id = pending_action.json()["verification_id"]
        verification = client.get(f"/v1/verifications/{verification_id}")
        assert verification.status_code == 200
        assert verification.json()["method"] == "human_confirmation"

        failed = client.post(
            f"/v1/verifications/{verification_id}/fail",
            json={
                "decided_by": "usr_ops",
                "reason": "Operator rejected the claimed result.",
                "evidence": {"source": "operator_review"},
                "confidence": 0.95,
            },
        )
        assert failed.status_code == 200
        assert failed.json()["status"] == "failed"

        failed_action = client.get(f"/v1/actions/{action.json()['id']}")
        operation = client.get(f"/v1/operations/{action.json()['operation_id']}")
        assert failed_action.json()["status"] == "failed"
        assert operation.json()["status"] == "failed"
    finally:
        store.capabilities[original_capability.id] = original_capability


def test_operator_can_connect_provider_and_deploy_agent() -> None:
    client = TestClient(create_app())

    connection = client.post(
        "/v1/provider-connections",
        params={"created_by": "usr_ops"},
        json={
            "name": "OpenAI production",
            "kind": "llm",
            "provider": "openai",
            "credential_ref": "secret://org_demo/openai/api-key",
            "default_model": "gpt-5",
            "allowed_models": ["gpt-5", "gpt-5-mini"],
            "metadata": {"region": "global"},
        },
    )
    assert connection.status_code == 200
    connection_payload = connection.json()
    assert connection_payload["status"] == "connected"
    assert connection_payload["created_by"] == "usr_ops"
    assert connection_payload["credential_ref"] == "secret://org_demo/openai/api-key"

    listed = client.get("/v1/provider-connections", params={"kind": "llm"})
    assert listed.status_code == 200
    assert any(item["id"] == connection_payload["id"] for item in listed.json())

    deployment = client.post(
        "/v1/agents/agt_infra_jlm/deployments",
        json={
            "provider_connection_id": connection_payload["id"],
            "model": "gpt-5-mini",
            "deployed_by": "usr_ops",
            "runtime_config": {"temperature": 0.2, "max_parallel_operations": 2},
        },
    )
    assert deployment.status_code == 200
    deployment_payload = deployment.json()
    assert deployment_payload["status"] == "active"
    assert deployment_payload["model"] == "gpt-5-mini"

    agent = client.get("/v1/agents/agt_infra_jlm")
    assert agent.status_code == 200
    assert agent.json()["status"] == "running"
    assert agent.json()["model_provider"] == connection_payload["id"]

    pause = client.post(f"/v1/agent-deployments/{deployment_payload['id']}/pause")
    assert pause.status_code == 200
    assert pause.json()["status"] == "paused"
    assert client.get("/v1/agents/agt_infra_jlm").json()["status"] == "paused"

    resume = client.post(f"/v1/agent-deployments/{deployment_payload['id']}/resume")
    assert resume.status_code == 200
    assert resume.json()["status"] == "active"
    assert client.get("/v1/agents/agt_infra_jlm").json()["status"] == "running"

    terminate = client.post(f"/v1/agent-deployments/{deployment_payload['id']}/terminate")
    assert terminate.status_code == 200
    assert terminate.json()["status"] == "terminated"
    assert client.get("/v1/agents/agt_infra_jlm").json()["status"] == "terminated"

    audit = client.get("/v1/audit?environment_id=env_master_jlm")
    assert audit.status_code == 200
    audit_types = {item["event_type"] for item in audit.json()}
    assert {
        "agent.deployed",
        "agent_deployment.paused",
        "agent_deployment.resumed",
        "agent_deployment.terminated",
    }.issubset(audit_types)


def test_operator_context_dashboard_and_provider_health_are_scoped() -> None:
    client = TestClient(create_app())

    context = client.get("/v1/operator/context")
    assert context.status_code == 200
    assert context.json() == {
        "operator_id": "usr_ops",
        "organization_id": "org_demo",
        "roles": ["owner", "approver"],
    }

    dashboard = client.get("/v1/operator/dashboard")
    assert dashboard.status_code == 200
    dashboard_payload = dashboard.json()
    assert dashboard_payload["context"]["organization_id"] == "org_demo"
    assert any(
        provider["id"] == "prv_demo_llm"
        for provider in dashboard_payload["provider_connections"]
    )
    assert dashboard_payload["agents"]

    health = client.get("/v1/provider-connections/prv_demo_llm/health")
    assert health.status_code == 200
    assert health.json()["credential_resolvable"] is True
    assert health.json()["credential_backend"] == "external_secret_manager"

    env_connection = client.post(
        "/v1/provider-connections",
        json={
            "name": "Missing env provider",
            "kind": "llm",
            "provider": "openai",
            "credential_ref": "env://MAGGICAL_MISSING_TEST_SECRET",
            "default_model": "gpt-5",
            "allowed_models": ["gpt-5"],
        },
    )
    assert env_connection.status_code == 200
    env_health = client.get(f"/v1/provider-connections/{env_connection.json()['id']}/health")
    assert env_health.status_code == 200
    assert env_health.json()["credential_resolvable"] is False
    assert "MAGGICAL_MISSING_TEST_SECRET" in env_health.json()["credential_reason"]


def test_operator_context_rejects_wrong_organization() -> None:
    store = get_store()
    store.organizations["org_other"] = Organization(id="org_other", name="Other Org")
    client = TestClient(create_app())

    response = client.get(
        "/v1/operator/dashboard",
        headers={"X-Operator-Id": "usr_ops", "X-Organization-Id": "org_other"},
    )

    assert response.status_code == 403


def test_deployment_rejects_disallowed_model() -> None:
    client = TestClient(create_app())

    connection = client.post(
        "/v1/provider-connections",
        json={
            "name": "Restricted LLM",
            "kind": "llm",
            "provider": "openai",
            "credential_ref": "secret://org_demo/restricted",
            "allowed_models": ["approved-model"],
        },
    )
    assert connection.status_code == 200

    deployment = client.post(
        "/v1/agents/agt_infra_jlm/deployments",
        json={
            "provider_connection_id": connection.json()["id"],
            "model": "unapproved-model",
            "deployed_by": "usr_ops",
        },
    )
    assert deployment.status_code == 409


def test_provider_connections_and_deployments_survive_store_recreation() -> None:
    client = TestClient(create_app())
    connection = client.post(
        "/v1/provider-connections",
        json={
            "name": "Persistent LLM",
            "kind": "llm",
            "provider": "openai",
            "credential_ref": "secret://org_demo/persistent",
            "default_model": "gpt-5",
            "allowed_models": ["gpt-5"],
        },
    )
    assert connection.status_code == 200
    deployment = client.post(
        "/v1/agents/agt_infra_jlm/deployments",
        json={
            "provider_connection_id": connection.json()["id"],
            "deployed_by": "usr_ops",
        },
    )
    assert deployment.status_code == 200

    get_store.cache_clear()
    restarted_client = TestClient(create_app())

    persisted_connection = restarted_client.get(
        f"/v1/provider-connections/{connection.json()['id']}"
    )
    persisted_deployment = restarted_client.get(
        f"/v1/agent-deployments/{deployment.json()['id']}"
    )
    assert persisted_connection.status_code == 200
    assert persisted_connection.json()["provider"] == "openai"
    assert persisted_deployment.status_code == 200
    assert persisted_deployment.json()["provider_connection_id"] == connection.json()["id"]


def test_runtime_handshake_requires_approval_then_verifies_and_remembers() -> None:
    client = TestClient(create_app())

    observation = client.post(
        "/v1/observations",
        json={
            "source_id": "src_municipality",
            "entity_id": "ent_road_001",
            "type": "road.status.changed",
            "payload": {"status": "blocked", "reason": "water-main repair"},
            "confidence": 0.94,
            "evidence_uri": "https://example.invalid/evidence/road-status",
        },
    )
    assert observation.status_code == 200

    state = client.get("/v1/agents/agt_infra_jlm/state")
    assert state.status_code == 200
    assert any(item["predicate"] == "road.status.changed" for item in state.json()["world"])

    plan = client.post(
        "/v1/goals/goal_delivery_continuity/plans",
        json={
            "agent_id": "agt_infra_jlm",
            "triggering_world_state": [observation.json()["id"]],
            "assumptions": ["Municipal feed is fresh and reliable."],
            "steps": [
                {
                    "order": 1,
                    "description": "Send route update to avoid the blocked corridor.",
                    "capability": "route.update",
                    "expected_outcome": {"type": "delivery_delay_reduced"},
                }
            ],
            "expected_outcomes": [{"type": "delivery_delay_reduced"}],
            "risk_assessment": {"risk_class": "medium"},
            "required_capabilities": ["route.update"],
        },
    )
    assert plan.status_code == 200
    plan_id = plan.json()["id"]

    action = client.post(
        "/v1/actions/propose",
        json={
            "agent_id": "agt_infra_jlm",
            "goal_id": "goal_delivery_continuity",
            "plan_id": plan_id,
            "capability": "route.update",
            "input": {"route_id": "route_82", "detour": "King George corridor"},
            "expected_outcome": {"type": "delivery_delay_reduced", "target": "under_15_minutes"},
            "idempotency_key": "goal_delivery_continuity-route_82-detour",
            "estimated_cost": 100,
        },
    )
    assert action.status_code == 200
    action_payload = action.json()
    assert action_payload["status"] == "approval_pending"
    approval_id = action_payload["approval_id"]

    approval = client.post(
        f"/v1/approvals/{approval_id}/approve",
        json={"decided_by": "usr_ops", "reason": "Operational continuity approved."},
    )
    assert approval.status_code == 200
    assert approval.json()["status"] == "approved"

    dispatched_action = client.get(f"/v1/actions/{action_payload['id']}")
    assert dispatched_action.status_code == 200
    assert dispatched_action.json()["status"] == "dispatched"
    operation_id = dispatched_action.json()["operation_id"]
    assert operation_id

    queued_operation = client.get(f"/v1/operations/{operation_id}")
    assert queued_operation.status_code == 200
    assert queued_operation.json()["status"] == "queued"

    run = client.post(f"/v1/operations/{operation_id}/run")
    assert run.status_code == 200
    assert run.json()["status"] == "succeeded"

    verified_action = client.get(f"/v1/actions/{action_payload['id']}")
    assert verified_action.status_code == 200
    assert verified_action.json()["status"] == "succeeded"
    assert verified_action.json()["verification_id"]

    operation = client.get(f"/v1/operations/{operation_id}")
    assert operation.status_code == 200
    assert operation.json()["status"] == "succeeded"
    assert operation.json()["action_id"] == action_payload["id"]

    memory = client.get("/v1/agents/agt_infra_jlm/memory")
    assert memory.status_code == 200
    assert any(item["related_action_id"] == action_payload["id"] for item in memory.json())

    audit = client.get("/v1/audit?environment_id=env_master_jlm")
    assert audit.status_code == 200
    audit_types = {item["event_type"] for item in audit.json()}
    assert {
        "observation.received",
        "policy.evaluated",
        "approval.requested",
        "approval.approved",
        "action.dispatched",
        "action.execution_receipt",
        "action.verified",
        "operation.queued",
        "operation.running",
        "operation.verification_pending",
        "operation.succeeded",
        "memory.created",
    }.issubset(audit_types)


def test_action_proposal_is_idempotent() -> None:
    client = TestClient(create_app())
    payload = {
        "agent_id": "agt_infra_jlm",
        "goal_id": "goal_delivery_continuity",
        "capability": "traffic.query",
        "input": {"area": "city-center"},
        "expected_outcome": {"type": "traffic_context_returned"},
        "idempotency_key": "traffic-context-city-center",
    }

    first = client.post("/v1/actions/propose", json=payload)
    second = client.post("/v1/actions/propose", json=payload)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["id"] == second.json()["id"]


def test_runtime_state_survives_store_recreation() -> None:
    client = TestClient(create_app())
    payload = {
        "agent_id": "agt_infra_jlm",
        "goal_id": "goal_delivery_continuity",
        "capability": "traffic.query",
        "input": {"area": "western-entrance"},
        "expected_outcome": {"type": "traffic_context_returned"},
        "idempotency_key": "traffic-context-western-entrance",
    }

    action = client.post("/v1/actions/propose", json=payload)
    assert action.status_code == 200
    action_id = action.json()["id"]
    operation_id = action.json()["operation_id"]

    run = client.post(f"/v1/operations/{operation_id}/run")
    assert run.status_code == 200
    assert run.json()["status"] == "succeeded"

    get_store.cache_clear()
    restarted_client = TestClient(create_app())
    persisted = restarted_client.get(f"/v1/actions/{action_id}")

    assert persisted.status_code == 200
    assert persisted.json()["id"] == action_id
    assert persisted.json()["status"] == "succeeded"
    assert persisted.json()["operation_id"]

    operation = restarted_client.get(f"/v1/operations/{persisted.json()['operation_id']}")
    assert operation.status_code == 200
    assert operation.json()["status"] == "succeeded"


def test_operation_runner_retries_recoverable_provider_errors() -> None:
    client = TestClient(create_app())
    action = client.post(
        "/v1/actions/propose",
        json={
            "agent_id": "agt_infra_jlm",
            "goal_id": "goal_delivery_continuity",
            "capability": "traffic.query",
            "input": {"area": "north-ring", "_simulate_retry_once": True},
            "expected_outcome": {"type": "traffic_context_returned"},
            "idempotency_key": "traffic-context-north-ring-retry",
        },
    )
    assert action.status_code == 200
    operation_id = action.json()["operation_id"]

    first_run = client.post(f"/v1/operations/{operation_id}/run")
    assert first_run.status_code == 200
    assert first_run.json()["status"] == "retrying"
    assert first_run.json()["attempt"] == 2

    second_run = client.post(f"/v1/operations/{operation_id}/run")
    assert second_run.status_code == 200
    assert second_run.json()["status"] == "succeeded"

    completed_action = client.get(f"/v1/actions/{action.json()['id']}")
    assert completed_action.status_code == 200
    assert completed_action.json()["status"] == "succeeded"


def test_operation_runner_marks_timeouts_uncertain() -> None:
    client = TestClient(create_app())
    action = client.post(
        "/v1/actions/propose",
        json={
            "agent_id": "agt_infra_jlm",
            "goal_id": "goal_delivery_continuity",
            "capability": "traffic.query",
            "input": {"area": "old-city", "_simulate_timeout": True},
            "expected_outcome": {"type": "traffic_context_returned"},
            "idempotency_key": "traffic-context-old-city-timeout",
        },
    )
    assert action.status_code == 200

    run = client.post(f"/v1/operations/{action.json()['operation_id']}/run")
    assert run.status_code == 200
    assert run.json()["status"] == "uncertain"
    assert run.json()["error"]["type"] == "timeout"

    uncertain_action = client.get(f"/v1/actions/{action.json()['id']}")
    assert uncertain_action.status_code == 200
    assert uncertain_action.json()["status"] == "uncertain"


def test_subsequent_observation_verification_waits_for_evidence() -> None:
    client = TestClient(create_app())
    strategies = client.get("/v1/verification/strategies")
    assert strategies.status_code == 200
    assert "subsequent_observation" in strategies.json()["registered_strategies"]

    action = client.post(
        "/v1/actions/propose",
        json={
            "agent_id": "agt_infra_jlm",
            "goal_id": "goal_delivery_continuity",
            "capability": "traffic.query",
            "input": {"area": "evidence-gated"},
            "expected_outcome": {
                "type": "traffic_context_returned.evidence",
                "requires_followup_observation": True,
            },
            "idempotency_key": "traffic-context-evidence-gated",
        },
    )
    assert action.status_code == 200
    operation_id = action.json()["operation_id"]

    run = client.post(f"/v1/operations/{operation_id}/run")
    assert run.status_code == 200
    assert run.json()["status"] == "verification_pending"

    pending_action = client.get(f"/v1/actions/{action.json()['id']}")
    assert pending_action.status_code == 200
    assert pending_action.json()["status"] == "verification_pending"
    pending_verification = client.get(f"/v1/actions/{action.json()['id']}/verification")
    assert pending_verification.status_code == 200
    assert pending_verification.json()["status"] == "pending"

    observation = client.post(
        "/v1/observations",
        json={
            "source_id": "src_municipality",
            "entity_id": "ent_road_001",
            "type": "traffic_context_returned.evidence",
            "payload": {"area": "evidence-gated", "provider": "municipal_feed"},
            "confidence": 0.91,
        },
    )
    assert observation.status_code == 200

    verified = client.post(f"/v1/actions/{action.json()['id']}/verify")
    assert verified.status_code == 200
    assert verified.json()["status"] == "succeeded"

    operation = client.get(f"/v1/operations/{operation_id}")
    assert operation.status_code == 200
    assert operation.json()["status"] == "succeeded"


def test_operation_runner_fails_when_capability_adapter_is_missing() -> None:
    client = TestClient(create_app())
    capability = client.post(
        "/v1/capabilities",
        json={
            "key": "sensor.read",
            "name": "Read field sensor",
            "description": "Reads a physical sensor through an external provider.",
            "risk_class": "low",
            "geographic_availability": ["env_master_jlm"],
        },
    )
    assert capability.status_code == 200

    agent = client.get("/v1/agents/agt_infra_jlm")
    assert agent.status_code == 200
    capability_ids = agent.json()["capability_ids"] + [capability.json()["id"]]
    patch = client.patch("/v1/agents/agt_infra_jlm", json={"capability_ids": capability_ids})
    assert patch.status_code == 200

    action = client.post(
        "/v1/actions/propose",
        json={
            "agent_id": "agt_infra_jlm",
            "goal_id": "goal_delivery_continuity",
            "capability": "sensor.read",
            "input": {"sensor_id": "sen_001"},
            "expected_outcome": {"type": "sensor_reading_returned"},
            "idempotency_key": "sensor-read-missing-adapter",
        },
    )
    assert action.status_code == 200

    run = client.post(f"/v1/operations/{action.json()['operation_id']}/run")
    assert run.status_code == 200
    assert run.json()["status"] == "failed"
    assert run.json()["error"]["type"] == "adapter_not_found"

    failed_action = client.get(f"/v1/actions/{action.json()['id']}")
    assert failed_action.status_code == 200
    assert failed_action.json()["status"] == "failed"


def test_operation_worker_tick_processes_queued_operations() -> None:
    client = TestClient(create_app())
    action = client.post(
        "/v1/actions/propose",
        json={
            "agent_id": "agt_infra_jlm",
            "goal_id": "goal_delivery_continuity",
            "capability": "traffic.query",
            "input": {"area": "worker-tick"},
            "expected_outcome": {"type": "traffic_context_returned"},
            "idempotency_key": "traffic-context-worker-tick",
        },
    )
    assert action.status_code == 200
    assert action.json()["status"] == "dispatched"
    operation_id = action.json()["operation_id"]

    worker = OperationWorker(get_store(), interval_seconds=0.01)
    operation = None
    for _ in range(10):
        operation = worker.tick()
        if operation is not None and operation.id == operation_id:
            break

    assert operation is not None
    assert operation.id == operation_id
    assert operation.status == "succeeded"
    assert worker.stats.processed >= 1

    completed_action = client.get(f"/v1/actions/{action.json()['id']}")
    assert completed_action.status_code == 200
    assert completed_action.json()["status"] == "succeeded"
