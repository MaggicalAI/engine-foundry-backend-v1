from maggical.capabilities.adapters import ExecutionResult
from maggical.domain.schemas import Capability, ExecutionReceipt, Operation


class DevTrafficQueryAdapter:
    key = "traffic.query"

    def execute(self, operation: Operation, capability: Capability) -> ExecutionResult:
        if operation.input.get("_simulate_timeout"):
            return ExecutionResult.timeout(
                {"type": "timeout", "message": "Capability execution timed out."}
            )
        if operation.input.get("_simulate_retry_once") and operation.attempt == 1:
            return ExecutionResult.retryable_error(
                {
                    "type": "transient_provider_error",
                    "message": "Provider asked to retry.",
                }
            )
        receipt = ExecutionReceipt(
            provider="maggical.dev_adapter.traffic",
            external_id=f"traffic_{operation.action_id}",
            payload={
                "capability": capability.key,
                "idempotency_key": operation.idempotency_key,
                "operation_id": operation.id,
                "attempt": operation.attempt,
                "area": operation.input.get("area"),
            },
        )
        return ExecutionResult.succeeded(
            receipt,
            verification_hint={"method": capability.verification_method, "source": "traffic_adapter"},
        )


class DevRouteUpdateAdapter:
    key = "route.update"

    def execute(self, operation: Operation, capability: Capability) -> ExecutionResult:
        if operation.input.get("_simulate_timeout"):
            return ExecutionResult.uncertain(
                {"type": "provider_unknown", "message": "Route provider accepted but did not confirm."}
            )
        if operation.input.get("_simulate_retry_once") and operation.attempt == 1:
            return ExecutionResult.retryable_error(
                {"type": "rate_limited", "message": "Route provider asked to retry."}
            )
        receipt = ExecutionReceipt(
            provider="maggical.dev_adapter.routes",
            external_id=f"route_{operation.action_id}",
            payload={
                "capability": capability.key,
                "idempotency_key": operation.idempotency_key,
                "operation_id": operation.id,
                "attempt": operation.attempt,
                "route_id": operation.input.get("route_id"),
                "detour": operation.input.get("detour"),
            },
        )
        return ExecutionResult.succeeded(
            receipt,
            verification_hint={"method": capability.verification_method, "source": "route_adapter"},
        )


def build_default_registry():
    from maggical.capabilities.adapters import CapabilityAdapterRegistry

    registry = CapabilityAdapterRegistry()
    registry.register(DevTrafficQueryAdapter())
    registry.register(DevRouteUpdateAdapter())
    return registry
