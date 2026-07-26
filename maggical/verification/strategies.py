from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Protocol

from maggical.domain.schemas import Action, Operation

if TYPE_CHECKING:
    from maggical.platform.store import RuntimeStore


class VerificationResultStatus(StrEnum):
    VERIFIED = "verified"
    PENDING = "pending"
    UNCERTAIN = "uncertain"
    FAILED = "failed"


@dataclass(frozen=True)
class VerificationResult:
    status: VerificationResultStatus
    evidence: dict = field(default_factory=dict)
    confidence: float = 0
    reason: str | None = None

    @classmethod
    def verified(cls, evidence: dict, confidence: float) -> "VerificationResult":
        return cls(status=VerificationResultStatus.VERIFIED, evidence=evidence, confidence=confidence)

    @classmethod
    def pending(cls, reason: str, evidence: dict | None = None) -> "VerificationResult":
        return cls(
            status=VerificationResultStatus.PENDING,
            evidence=evidence or {},
            confidence=0,
            reason=reason,
        )

    @classmethod
    def uncertain(cls, reason: str, evidence: dict | None = None) -> "VerificationResult":
        return cls(
            status=VerificationResultStatus.UNCERTAIN,
            evidence=evidence or {},
            confidence=0.35,
            reason=reason,
        )

    @classmethod
    def failed(cls, reason: str, evidence: dict | None = None) -> "VerificationResult":
        return cls(
            status=VerificationResultStatus.FAILED,
            evidence=evidence or {},
            confidence=0,
            reason=reason,
        )


class VerificationStrategy(Protocol):
    method: str

    def evaluate(
        self, action: Action, operation: Operation | None, store: "RuntimeStore"
    ) -> VerificationResult:
        ...


class VerificationStrategyRegistry:
    def __init__(self) -> None:
        self._strategies: dict[str, VerificationStrategy] = {}

    def register(self, strategy: VerificationStrategy) -> None:
        self._strategies[strategy.method] = strategy

    def get(self, method: str) -> VerificationStrategy | None:
        return self._strategies.get(method)

    def methods(self) -> list[str]:
        return sorted(self._strategies)


class ProviderConfirmationStrategy:
    method = "provider_confirmation"

    def evaluate(
        self, action: Action, operation: Operation | None, store: "RuntimeStore"
    ) -> VerificationResult:
        receipt = action.execution_receipt or (operation.receipt if operation else None)
        if receipt is None:
            return VerificationResult.pending("provider receipt is not available")
        return VerificationResult.verified(
            {
                "method": self.method,
                "receipt_id": receipt.external_id,
                "provider": receipt.provider,
                "expected_outcome": action.expected_outcome,
            },
            confidence=0.92,
        )


class SubsequentObservationStrategy:
    method = "subsequent_observation"

    def evaluate(
        self, action: Action, operation: Operation | None, store: "RuntimeStore"
    ) -> VerificationResult:
        expected_type = action.expected_outcome.get("type")
        requires_followup = bool(action.expected_outcome.get("requires_followup_observation"))
        matching_observations = [
            assertion.id
            for assertion in store.world_assertions.values()
            if assertion.environment_id == action.environment_id
            if assertion.predicate == expected_type
        ]
        if matching_observations:
            return VerificationResult.verified(
                {
                    "method": self.method,
                    "world_assertion_ids": matching_observations,
                    "expected_outcome": action.expected_outcome,
                },
                confidence=0.88,
            )
        receipt = action.execution_receipt or (operation.receipt if operation else None)
        if receipt is not None and not requires_followup:
            return VerificationResult.verified(
                {
                    "method": self.method,
                    "receipt_id": receipt.external_id,
                    "provider": receipt.provider,
                    "expected_outcome": action.expected_outcome,
                },
                confidence=0.78,
            )
        return VerificationResult.pending(
            "waiting for subsequent observation matching expected outcome",
            {"expected_outcome": action.expected_outcome},
        )


class HumanConfirmationStrategy:
    method = "human_confirmation"

    def evaluate(
        self, action: Action, operation: Operation | None, store: "RuntimeStore"
    ) -> VerificationResult:
        return VerificationResult.pending(
            "waiting for human confirmation",
            {"action_id": action.id, "operation_id": operation.id if operation else None},
        )

def build_default_verification_registry() -> VerificationStrategyRegistry:
    registry = VerificationStrategyRegistry()
    registry.register(ProviderConfirmationStrategy())
    registry.register(SubsequentObservationStrategy())
    registry.register(HumanConfirmationStrategy())
    return registry
