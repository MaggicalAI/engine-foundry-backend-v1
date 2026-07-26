from datetime import UTC, datetime
from typing import TYPE_CHECKING

from maggical.capabilities.adapters import ExecutionResultStatus
from maggical.domain.enums import ActionStatus, OperationStatus
from maggical.domain.schemas import ExecutionReceipt, Operation

if TYPE_CHECKING:
    from maggical.domain.schemas import Action
    from maggical.platform.store import RuntimeStore


class OperationService:
    def __init__(self, store: "RuntimeStore") -> None:
        self.store = store

    def create_for_action(self, action: "Action") -> Operation:
        capability = self.store.find_capability_by_key(action.capability)
        operation = Operation(
            id=self.store.ids.next("op"),
            action_id=action.id,
            agent_id=action.agent_id,
            environment_id=action.environment_id,
            operation_type=f"capability.{action.capability}",
            status=OperationStatus.QUEUED,
            timeout_seconds=capability.timeout_seconds,
            idempotency_key=action.idempotency_key,
            input=action.input,
        )
        self.store.operations[operation.id] = operation
        agent = self.store.get(self.store.agents, action.agent_id, "agent")
        self.store.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.id,
            event_type="operation.queued",
            subject_type="operation",
            subject_id=operation.id,
            payload=operation.model_dump(mode="json"),
        )
        return operation

    def mark_running(self, operation_id: str) -> Operation:
        operation = self.store.get(self.store.operations, operation_id, "operation")
        updated = operation.model_copy(
            update={
                "status": OperationStatus.RUNNING,
                "started_at": datetime.now(UTC),
                "updated_at": datetime.now(UTC),
            }
        )
        self.store.operations[operation.id] = updated
        self._audit_transition(updated, "operation.running")
        return updated

    def mark_verification_pending(
        self, operation_id: str, receipt: ExecutionReceipt
    ) -> Operation:
        operation = self.store.get(self.store.operations, operation_id, "operation")
        updated = operation.model_copy(
            update={
                "status": OperationStatus.VERIFICATION_PENDING,
                "receipt": receipt,
                "updated_at": datetime.now(UTC),
            }
        )
        self.store.operations[operation.id] = updated
        self._audit_transition(updated, "operation.verification_pending")
        return updated

    def mark_succeeded(self, operation_id: str) -> Operation:
        operation = self.store.get(self.store.operations, operation_id, "operation")
        updated = operation.model_copy(
            update={
                "status": OperationStatus.SUCCEEDED,
                "completed_at": datetime.now(UTC),
                "updated_at": datetime.now(UTC),
            }
        )
        self.store.operations[operation.id] = updated
        self._audit_transition(updated, "operation.succeeded")
        return updated

    def mark_retrying(self, operation_id: str, error: dict) -> Operation:
        operation = self.store.get(self.store.operations, operation_id, "operation")
        updated = operation.model_copy(
            update={
                "status": OperationStatus.RETRYING,
                "attempt": operation.attempt + 1,
                "error": error,
                "updated_at": datetime.now(UTC),
            }
        )
        self.store.operations[operation.id] = updated
        self._audit_transition(updated, "operation.retrying")
        return updated

    def mark_uncertain(self, operation_id: str, error: dict) -> Operation:
        operation = self.store.get(self.store.operations, operation_id, "operation")
        updated = operation.model_copy(
            update={
                "status": OperationStatus.UNCERTAIN,
                "error": error,
                "completed_at": datetime.now(UTC),
                "updated_at": datetime.now(UTC),
            }
        )
        self.store.operations[operation.id] = updated
        self._audit_transition(updated, "operation.uncertain")
        return updated

    def mark_failed(self, operation_id: str, error: dict) -> Operation:
        operation = self.store.get(self.store.operations, operation_id, "operation")
        updated = operation.model_copy(
            update={
                "status": OperationStatus.FAILED,
                "error": error,
                "completed_at": datetime.now(UTC),
                "updated_at": datetime.now(UTC),
            }
        )
        self.store.operations[operation.id] = updated
        self._audit_transition(updated, "operation.failed")
        return updated

    def run_next(self) -> Operation | None:
        candidates = [
            operation
            for operation in self.store.operations.values()
            if operation.status in {OperationStatus.QUEUED, OperationStatus.RETRYING}
        ]
        if not candidates:
            return None
        operation = sorted(candidates, key=lambda item: item.queued_at)[0]
        return self.run(operation.id)

    def run(self, operation_id: str) -> Operation:
        operation = self.store.get(self.store.operations, operation_id, "operation")
        if operation.status not in {OperationStatus.QUEUED, OperationStatus.RETRYING}:
            return operation

        action = self.store.get(self.store.actions, operation.action_id, "action")
        capability = self.store.find_capability_by_key(action.capability)
        adapter = self.store.capability_adapters.get(capability.key)
        if adapter is None:
            failed = self.mark_failed(
                operation.id,
                {
                    "type": "adapter_not_found",
                    "message": f"No adapter registered for capability {capability.key}.",
                },
            )
            self.store.actions[action.id] = action.model_copy(
                update={"status": ActionStatus.FAILED, "updated_at": datetime.now(UTC)}
            )
            self._audit_action_transition(action.id, "action.failed", failed.error or {})
            return failed

        self.mark_running(operation.id)
        running_action = action.model_copy(
            update={"status": ActionStatus.EXECUTING, "updated_at": datetime.now(UTC)}
        )
        self.store.actions[action.id] = running_action

        result = adapter.execute(operation, capability)

        if result.status in {ExecutionResultStatus.TIMEOUT, ExecutionResultStatus.UNCERTAIN}:
            uncertain = self.mark_uncertain(
                operation.id,
                result.error,
            )
            self.store.actions[action.id] = running_action.model_copy(
                update={"status": ActionStatus.UNCERTAIN, "updated_at": datetime.now(UTC)}
            )
            self._audit_action_transition(action.id, "action.uncertain", uncertain.error or {})
            return uncertain

        if result.status == ExecutionResultStatus.RETRYABLE_ERROR:
            retrying = self.mark_retrying(
                operation.id,
                result.error,
            )
            self.store.actions[action.id] = running_action.model_copy(
                update={"status": ActionStatus.DISPATCHED, "updated_at": datetime.now(UTC)}
            )
            return retrying

        if result.status == ExecutionResultStatus.FAILED:
            failed = self.mark_failed(operation.id, result.error)
            self.store.actions[action.id] = running_action.model_copy(
                update={"status": ActionStatus.FAILED, "updated_at": datetime.now(UTC)}
            )
            self._audit_action_transition(action.id, "action.failed", failed.error or {})
            return failed

        if result.receipt is None:
            uncertain = self.mark_uncertain(
                operation.id,
                {"type": "missing_receipt", "message": "Adapter succeeded without a receipt."},
            )
            self.store.actions[action.id] = running_action.model_copy(
                update={"status": ActionStatus.UNCERTAIN, "updated_at": datetime.now(UTC)}
            )
            self._audit_action_transition(action.id, "action.uncertain", uncertain.error or {})
            return uncertain

        receipt = result.receipt
        self.mark_verification_pending(operation.id, receipt)
        verification_pending = running_action.model_copy(
            update={
                "status": ActionStatus.VERIFICATION_PENDING,
                "execution_receipt": receipt,
                "updated_at": datetime.now(UTC),
            }
        )
        self.store.actions[action.id] = verification_pending
        self._audit_action_transition(
            action.id,
            "action.execution_receipt",
            receipt.model_dump(mode="json") | {"verification_hint": result.verification_hint},
        )
        self.store.verification_service.verify_action(action.id)
        return self.store.get(self.store.operations, operation.id, "operation")

    def _audit_transition(self, operation: Operation, event_type: str) -> None:
        agent = self.store.get(self.store.agents, operation.agent_id, "agent")
        self.store.record_audit(
            organization_id=agent.organization_id,
            environment_id=operation.environment_id,
            actor_id=operation.agent_id,
            event_type=event_type,
            subject_type="operation",
            subject_id=operation.id,
            payload=operation.model_dump(mode="json"),
        )

    def _audit_action_transition(self, action_id: str, event_type: str, payload: dict) -> None:
        action = self.store.get(self.store.actions, action_id, "action")
        agent = self.store.get(self.store.agents, action.agent_id, "agent")
        self.store.record_audit(
            organization_id=agent.organization_id,
            environment_id=action.environment_id,
            actor_id=action.agent_id,
            event_type=event_type,
            subject_type="action",
            subject_id=action.id,
            payload=payload,
        )
