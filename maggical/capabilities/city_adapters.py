from typing import TYPE_CHECKING

from maggical.capabilities.adapters import ExecutionResult
from maggical.domain.schemas import Capability, ExecutionReceipt, InvestmentScenarioCreate, Operation

if TYPE_CHECKING:
    from maggical.platform.store import RuntimeStore


class CityContextQueryAdapter:
    key = "city.context.query"

    def __init__(self, store: "RuntimeStore") -> None:
        self.store = store

    def execute(self, operation: Operation, capability: Capability) -> ExecutionResult:
        neighborhood_id = operation.input.get("neighborhood_id")
        if not neighborhood_id:
            return ExecutionResult.failed(
                {"type": "invalid_input", "message": "neighborhood_id is required."}
            )
        context = self.store.city_intelligence_service.neighborhood_context(neighborhood_id)
        return ExecutionResult.succeeded(
            ExecutionReceipt(
                provider="maggical.city_intelligence",
                external_id=f"city_context_{operation.action_id}",
                payload=context.model_dump(mode="json"),
            ),
            verification_hint={"method": capability.verification_method, "source": "city_context"},
        )


class FinanceScenarioSimulationAdapter:
    key = "finance.scenario.simulate"

    def __init__(self, store: "RuntimeStore") -> None:
        self.store = store

    def execute(self, operation: Operation, capability: Capability) -> ExecutionResult:
        try:
            scenario = self.store.city_intelligence_service.create_scenario(
                InvestmentScenarioCreate.model_validate(operation.input)
            )
        except Exception as exc:
            return ExecutionResult.failed({"type": "invalid_scenario", "message": str(exc)})
        return ExecutionResult.succeeded(
            ExecutionReceipt(
                provider="maggical.city_intelligence",
                external_id=scenario.id,
                payload=scenario.model_dump(mode="json"),
            ),
            verification_hint={"method": capability.verification_method, "source": "scenario_engine"},
        )
