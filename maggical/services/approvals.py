from datetime import UTC, datetime
from typing import TYPE_CHECKING

from maggical.domain.enums import ActionStatus, ApprovalStatus
from maggical.domain.schemas import Approval, PolicyEvaluation

if TYPE_CHECKING:
    from maggical.domain.schemas import Action
    from maggical.platform.store import RuntimeStore


class ApprovalService:
    def __init__(self, store: "RuntimeStore") -> None:
        self.store = store

    def request(self, action: "Action", evaluation: PolicyEvaluation) -> Approval:
        approval = Approval(
            id=self.store.ids.next("appr"),
            action_id=action.id,
            agent_id=action.agent_id,
            requested_reason="; ".join(evaluation.reasons),
            payload_hash=f"{hash(action.model_dump_json()) & 0xFFFFFFFF:x}",
            policy_version=evaluation.policy_version,
        )
        self.store.approvals[approval.id] = approval
        agent = self.store.get(self.store.agents, action.agent_id, "agent")
        self.store.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.id,
            event_type="approval.requested",
            subject_type="approval",
            subject_id=approval.id,
            payload=approval.model_dump(mode="json"),
        )
        return approval

    def approve(self, approval_id: str, decided_by: str, reason: str) -> Approval:
        approval = self.store.get(self.store.approvals, approval_id, "approval")
        if approval.status != ApprovalStatus.PENDING:
            raise self.store.conflict_error("approval is no longer pending")
        action = self.store.get(self.store.actions, approval.action_id, "action")
        agent = self.store.get(self.store.agents, action.agent_id, "agent")
        updated = approval.model_copy(
            update={
                "status": ApprovalStatus.APPROVED,
                "decided_by": decided_by,
                "decision_reason": reason,
                "decided_at": datetime.now(UTC),
            }
        )
        self.store.approvals[approval.id] = updated
        self.store.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=decided_by,
            event_type="approval.approved",
            subject_type="approval",
            subject_id=approval.id,
            payload={"reason": reason},
        )
        self.store.action_service.dispatch(action.id)
        return updated

    def reject(self, approval_id: str, decided_by: str, reason: str) -> Approval:
        approval = self.store.get(self.store.approvals, approval_id, "approval")
        if approval.status != ApprovalStatus.PENDING:
            raise self.store.conflict_error("approval is no longer pending")
        action = self.store.get(self.store.actions, approval.action_id, "action")
        agent = self.store.get(self.store.agents, action.agent_id, "agent")
        updated = approval.model_copy(
            update={
                "status": ApprovalStatus.REJECTED,
                "decided_by": decided_by,
                "decision_reason": reason,
                "decided_at": datetime.now(UTC),
            }
        )
        self.store.approvals[approval.id] = updated
        self.store.actions[action.id] = action.model_copy(
            update={"status": ActionStatus.FAILED, "updated_at": datetime.now(UTC)}
        )
        self.store.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=decided_by,
            event_type="approval.rejected",
            subject_type="approval",
            subject_id=approval.id,
            payload={"reason": reason},
        )
        return updated
