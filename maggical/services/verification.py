from datetime import UTC, datetime
from typing import TYPE_CHECKING

from maggical.domain.enums import ActionStatus, AgentStatus, MemoryKind, VerificationStatus
from maggical.domain.schemas import MemoryCreate, Verification
from maggical.verification.strategies import VerificationResultStatus

if TYPE_CHECKING:
    from maggical.platform.store import RuntimeStore


class VerificationService:
    def __init__(self, store: "RuntimeStore") -> None:
        self.store = store

    def list_verifications(
        self,
        status: str | None = None,
        method: str | None = None,
        agent_id: str | None = None,
        environment_id: str | None = None,
        action_id: str | None = None,
    ) -> list[Verification]:
        verifications = list(self.store.verifications.values())
        if status:
            verifications = [item for item in verifications if item.status == status]
        if method:
            verifications = [item for item in verifications if item.method == method]
        if action_id:
            verifications = [item for item in verifications if item.action_id == action_id]
        if agent_id or environment_id:
            filtered = []
            for verification in verifications:
                action = self.store.actions.get(verification.action_id)
                if action is None:
                    continue
                if agent_id and action.agent_id != agent_id:
                    continue
                if environment_id and action.environment_id != environment_id:
                    continue
                filtered.append(verification)
            verifications = filtered
        return sorted(verifications, key=lambda item: item.updated_at, reverse=True)

    def verify_action(self, action_id: str):
        action = self.store.get(self.store.actions, action_id, "action")
        agent = self.store.get(self.store.agents, action.agent_id, "agent")
        capability = self.store.find_capability_by_key(action.capability)
        operation = (
            self.store.get(self.store.operations, action.operation_id, "operation")
            if action.operation_id
            else None
        )
        strategy = self.store.verification_strategies.get(capability.verification_method)
        if strategy is None:
            result_status = VerificationResultStatus.UNCERTAIN
            evidence = {
                "reason": f"No verification strategy registered for {capability.verification_method}.",
                "expected_outcome": action.expected_outcome,
            }
            confidence = 0.2
            reason = evidence["reason"]
        else:
            result = strategy.evaluate(action, operation, self.store)
            result_status = result.status
            evidence = result.evidence
            confidence = result.confidence
            reason = result.reason

        verification_status = {
            VerificationResultStatus.VERIFIED: VerificationStatus.VERIFIED,
            VerificationResultStatus.PENDING: VerificationStatus.PENDING,
            VerificationResultStatus.UNCERTAIN: VerificationStatus.UNCERTAIN,
            VerificationResultStatus.FAILED: VerificationStatus.FAILED,
        }[result_status]
        verification_id = (
            action.verification_id
            if action.verification_id and action.verification_id in self.store.verifications
            else self.store.ids.next("ver")
        )
        now = datetime.now(UTC)
        previous = self.store.verifications.get(verification_id)
        verification = Verification(
            id=verification_id,
            action_id=action.id,
            method=capability.verification_method,
            status=verification_status,
            confidence=confidence,
            verified_at=now if verification_status == VerificationStatus.VERIFIED else None,
            created_at=previous.created_at if previous else now,
            updated_at=now,
            evidence=evidence | ({"reason": reason} if reason else {}),
        )
        self.store.verifications[verification.id] = verification

        if verification_status == VerificationStatus.PENDING:
            pending_action = action.model_copy(
                update={
                    "status": ActionStatus.VERIFICATION_PENDING,
                    "verification_id": verification.id,
                    "updated_at": datetime.now(UTC),
                }
            )
            self.store.actions[action.id] = pending_action
            self._audit_verification(agent, action.id, "action.verification_pending", verification)
            return pending_action

        if verification_status == VerificationStatus.UNCERTAIN:
            uncertain_action = action.model_copy(
                update={
                    "status": ActionStatus.UNCERTAIN,
                    "verification_id": verification.id,
                    "updated_at": datetime.now(UTC),
                }
            )
            self.store.actions[action.id] = uncertain_action
            if action.operation_id:
                self.store.operation_service.mark_uncertain(action.operation_id, verification.evidence)
            self._audit_verification(agent, action.id, "action.verification_uncertain", verification)
            return uncertain_action

        if verification_status == VerificationStatus.FAILED:
            failed_action = action.model_copy(
                update={
                    "status": ActionStatus.FAILED,
                    "verification_id": verification.id,
                    "updated_at": datetime.now(UTC),
                }
            )
            self.store.actions[action.id] = failed_action
            if action.operation_id:
                self.store.operation_service.mark_failed(action.operation_id, verification.evidence)
            self._audit_verification(agent, action.id, "action.verification_failed", verification)
            return failed_action

        succeeded = action.model_copy(
            update={
                "status": ActionStatus.SUCCEEDED,
                "verification_id": verification.id,
                "updated_at": datetime.now(UTC),
            }
        )
        self.store.actions[action.id] = succeeded
        if action.operation_id:
            self.store.operation_service.mark_succeeded(action.operation_id)
        self._audit_verification(agent, action.id, "action.verified", verification)
        self.store.memory_service.create(
            MemoryCreate(
                agent_id=agent.id,
                environment_id=agent.environment_id,
                kind=MemoryKind.EPISODIC,
                summary=f"Executed {action.capability} and verified the expected outcome.",
                content={"action_id": action.id, "verification_id": verification.id},
                related_action_id=action.id,
            )
        )
        if agent.status == AgentStatus.WAITING_FOR_APPROVAL:
            self.store.set_agent_status(agent.id, AgentStatus.RUNNING, "agent.resumed_after_approval")
        return succeeded

    def confirm(
        self,
        verification_id: str,
        decided_by: str,
        reason: str,
        evidence: dict,
        confidence: float,
    ) -> Verification:
        return self._decide(
            verification_id,
            VerificationStatus.VERIFIED,
            decided_by,
            reason,
            evidence,
            confidence,
        )

    def fail(
        self,
        verification_id: str,
        decided_by: str,
        reason: str,
        evidence: dict,
        confidence: float,
    ) -> Verification:
        return self._decide(
            verification_id,
            VerificationStatus.FAILED,
            decided_by,
            reason,
            evidence,
            confidence,
        )

    def mark_uncertain(
        self,
        verification_id: str,
        decided_by: str,
        reason: str,
        evidence: dict,
        confidence: float,
    ) -> Verification:
        return self._decide(
            verification_id,
            VerificationStatus.UNCERTAIN,
            decided_by,
            reason,
            evidence,
            confidence,
        )

    def _decide(
        self,
        verification_id: str,
        status: VerificationStatus,
        decided_by: str,
        reason: str,
        evidence: dict,
        confidence: float,
    ) -> Verification:
        verification = self.store.get(self.store.verifications, verification_id, "verification")
        if verification.status != VerificationStatus.PENDING:
            raise self.store.conflict_error("only pending verifications can be decided")

        action = self.store.get(self.store.actions, verification.action_id, "action")
        agent = self.store.get(self.store.agents, action.agent_id, "agent")
        now = datetime.now(UTC)
        decision_evidence = verification.evidence | {
            "manual_decision": {
                "decided_by": decided_by,
                "reason": reason,
                "evidence": evidence,
            }
        }
        updated = verification.model_copy(
            update={
                "status": status,
                "confidence": confidence,
                "evidence": decision_evidence,
                "verified_at": now if status == VerificationStatus.VERIFIED else None,
                "updated_at": now,
            }
        )
        self.store.verifications[updated.id] = updated

        if status == VerificationStatus.VERIFIED:
            self._mark_action_succeeded(action, agent, updated)
            self._audit_verification(agent, action.id, "verification.confirmed", updated)
            return updated

        if status == VerificationStatus.FAILED:
            failed_action = action.model_copy(
                update={
                    "status": ActionStatus.FAILED,
                    "verification_id": updated.id,
                    "updated_at": now,
                }
            )
            self.store.actions[action.id] = failed_action
            if action.operation_id:
                self.store.operation_service.mark_failed(action.operation_id, decision_evidence)
            self._audit_verification(agent, action.id, "verification.failed", updated)
            return updated

        uncertain_action = action.model_copy(
            update={
                "status": ActionStatus.UNCERTAIN,
                "verification_id": updated.id,
                "updated_at": now,
            }
        )
        self.store.actions[action.id] = uncertain_action
        if action.operation_id:
            self.store.operation_service.mark_uncertain(action.operation_id, decision_evidence)
        self._audit_verification(agent, action.id, "verification.uncertain", updated)
        return updated

    def _audit_verification(self, agent, action_id: str, event_type: str, verification: Verification) -> None:
        self.store.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.id,
            event_type=event_type,
            subject_type="action",
            subject_id=action_id,
            payload=verification.model_dump(mode="json"),
        )

    def _mark_action_succeeded(self, action, agent, verification: Verification) -> None:
        now = datetime.now(UTC)
        succeeded = action.model_copy(
            update={
                "status": ActionStatus.SUCCEEDED,
                "verification_id": verification.id,
                "updated_at": now,
            }
        )
        self.store.actions[action.id] = succeeded
        if action.operation_id:
            self.store.operation_service.mark_succeeded(action.operation_id)
        self.store.memory_service.create(
            MemoryCreate(
                agent_id=agent.id,
                environment_id=agent.environment_id,
                kind=MemoryKind.EPISODIC,
                summary=f"Executed {action.capability} and manually verified the expected outcome.",
                content={"action_id": action.id, "verification_id": verification.id},
                related_action_id=action.id,
            )
        )
        if agent.status == AgentStatus.WAITING_FOR_APPROVAL:
            self.store.set_agent_status(agent.id, AgentStatus.RUNNING, "agent.resumed_after_approval")
