from datetime import UTC, datetime
from typing import TYPE_CHECKING

from maggical.domain.enums import ActionStatus, AgentStatus, PolicyDecision
from maggical.domain.schemas import Action, ActionProposal, PolicyEvaluationRequest

if TYPE_CHECKING:
    from maggical.platform.store import RuntimeStore


class ActionService:
    def __init__(self, store: "RuntimeStore") -> None:
        self.store = store

    def propose(self, proposal: ActionProposal) -> Action:
        agent = self.store.get(self.store.agents, proposal.agent_id, "agent")
        self.store.get(self.store.goals, proposal.goal_id, "goal")
        if proposal.plan_id is not None:
            self.store.get(self.store.plans, proposal.plan_id, "plan")
        capability = self.store.find_capability_by_key(proposal.capability)

        duplicate = next(
            (
                action
                for action in self.store.actions.values()
                if action.idempotency_key == proposal.idempotency_key
                and action.agent_id == proposal.agent_id
                and action.capability == proposal.capability
            ),
            None,
        )
        if duplicate:
            return duplicate

        action = Action(
            id=self.store.ids.next("act"),
            environment_id=agent.environment_id,
            status=ActionStatus.POLICY_CHECK,
            **proposal.model_dump(),
        )
        self.store.actions[action.id] = action
        self.store.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.id,
            event_type="action.proposed",
            subject_type="action",
            subject_id=action.id,
            payload=action.model_dump(mode="json"),
        )

        evaluation = self.store.policy_service.evaluate(
            PolicyEvaluationRequest(
                agent_id=proposal.agent_id,
                capability=proposal.capability,
                input=proposal.input,
                estimated_cost=proposal.estimated_cost,
                risk_class=capability.risk_class,
            ),
            action_id=action.id,
        )
        action = action.model_copy(
            update={"policy_evaluation_id": evaluation.id, "updated_at": datetime.now(UTC)}
        )
        self.store.actions[action.id] = action

        if evaluation.decision == PolicyDecision.ALLOW:
            return self.dispatch(action.id)
        if evaluation.decision == PolicyDecision.REQUIRE_APPROVAL:
            approval = self.store.approval_service.request(action, evaluation)
            waiting_action = action.model_copy(
                update={
                    "status": ActionStatus.APPROVAL_PENDING,
                    "approval_id": approval.id,
                    "updated_at": datetime.now(UTC),
                }
            )
            self.store.actions[action.id] = waiting_action
            self.store.set_agent_status(
                agent.id, AgentStatus.WAITING_FOR_APPROVAL, "agent.waiting_for_approval"
            )
            return waiting_action

        denied_action = action.model_copy(
            update={"status": ActionStatus.FAILED, "updated_at": datetime.now(UTC)}
        )
        self.store.actions[action.id] = denied_action
        return denied_action

    def dispatch(self, action_id: str) -> Action:
        action = self.store.get(self.store.actions, action_id, "action")
        agent = self.store.get(self.store.agents, action.agent_id, "agent")
        capability = self.store.find_capability_by_key(action.capability)

        reevaluation = self.store.policy_service.evaluate(
            PolicyEvaluationRequest(
                agent_id=action.agent_id,
                capability=action.capability,
                input=action.input,
                estimated_cost=action.estimated_cost,
                risk_class="low" if action.approval_id else capability.risk_class,
            ),
            action_id=action.id,
        )
        if reevaluation.decision in {PolicyDecision.DENY, PolicyDecision.REQUIRE_MORE_EVIDENCE}:
            failed = action.model_copy(
                update={
                    "status": ActionStatus.FAILED,
                    "policy_evaluation_id": reevaluation.id,
                    "updated_at": datetime.now(UTC),
                }
            )
            self.store.actions[action.id] = failed
            return failed

        operation = self.store.operation_service.create_for_action(action)
        dispatched = action.model_copy(
            update={
                "status": ActionStatus.DISPATCHED,
                "policy_evaluation_id": reevaluation.id,
                "operation_id": operation.id,
                "updated_at": datetime.now(UTC),
            }
        )
        self.store.actions[action.id] = dispatched
        self.store.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.id,
            event_type="action.dispatched",
            subject_type="action",
            subject_id=action.id,
            payload={"operation_id": operation.id, "status": "queued"},
        )
        return dispatched
