from typing import TYPE_CHECKING

from maggical.domain.enums import PolicyDecision
from maggical.domain.schemas import PolicyEvaluation, PolicyEvaluationRequest

if TYPE_CHECKING:
    from maggical.platform.store import RuntimeStore


class PolicyService:
    def __init__(self, store: "RuntimeStore") -> None:
        self.store = store

    def evaluate(
        self, data: PolicyEvaluationRequest, action_id: str | None = None
    ) -> PolicyEvaluation:
        agent = self.store.get(self.store.agents, data.agent_id, "agent")
        policy_set = self.store.get(self.store.policy_sets, agent.policy_set_id, "policy_set")
        capability = self.store.find_capability_by_key(data.capability)
        risk_class = data.risk_class or capability.risk_class
        reasons: list[str] = []
        decision = PolicyDecision.ALLOW

        if not capability.healthy:
            decision = PolicyDecision.DENY
            reasons.append("capability is unhealthy")
        elif (
            capability.geographic_availability
            and agent.environment_id not in capability.geographic_availability
        ):
            decision = PolicyDecision.DENY
            reasons.append("capability is outside the agent environment")
        elif risk_class in {"medium", "high"}:
            decision = PolicyDecision.REQUIRE_APPROVAL
            reasons.append(f"{risk_class} risk physical-world action requires human approval")
        elif data.estimated_cost > 5000:
            decision = PolicyDecision.REQUIRE_APPROVAL
            reasons.append("estimated cost exceeds approval threshold")
        elif (
            data.world_state_freshness_seconds is not None
            and data.world_state_freshness_seconds > 3600
        ):
            decision = PolicyDecision.REQUIRE_MORE_EVIDENCE
            reasons.append("world state is older than the allowed freshness window")

        if not reasons:
            reasons.append("no blocking policy rules matched")

        evaluation = PolicyEvaluation(
            id=self.store.ids.next("peval"),
            policy_set_id=policy_set.id,
            action_id=action_id,
            decision=decision,
            reasons=reasons,
            policy_version=policy_set.version,
        )
        self.store.policy_evaluations[evaluation.id] = evaluation
        self.store.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.id,
            event_type="policy.evaluated",
            subject_type="policy_evaluation",
            subject_id=evaluation.id,
            payload=evaluation.model_dump(mode="json"),
        )
        return evaluation
