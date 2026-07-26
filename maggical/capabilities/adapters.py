from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from maggical.domain.schemas import Capability, ExecutionReceipt, Operation


class ExecutionResultStatus(StrEnum):
    SUCCEEDED = "succeeded"
    RETRYABLE_ERROR = "retryable_error"
    TIMEOUT = "timeout"
    UNCERTAIN = "uncertain"
    FAILED = "failed"


@dataclass(frozen=True)
class ExecutionResult:
    status: ExecutionResultStatus
    receipt: ExecutionReceipt | None = None
    error: dict = field(default_factory=dict)
    verification_hint: dict = field(default_factory=dict)

    @classmethod
    def succeeded(
        cls, receipt: ExecutionReceipt, verification_hint: dict | None = None
    ) -> "ExecutionResult":
        return cls(
            status=ExecutionResultStatus.SUCCEEDED,
            receipt=receipt,
            verification_hint=verification_hint or {},
        )

    @classmethod
    def retryable_error(cls, error: dict) -> "ExecutionResult":
        return cls(status=ExecutionResultStatus.RETRYABLE_ERROR, error=error)

    @classmethod
    def timeout(cls, error: dict) -> "ExecutionResult":
        return cls(status=ExecutionResultStatus.TIMEOUT, error=error)

    @classmethod
    def uncertain(cls, error: dict) -> "ExecutionResult":
        return cls(status=ExecutionResultStatus.UNCERTAIN, error=error)

    @classmethod
    def failed(cls, error: dict) -> "ExecutionResult":
        return cls(status=ExecutionResultStatus.FAILED, error=error)


class CapabilityAdapter(Protocol):
    key: str

    def execute(self, operation: Operation, capability: Capability) -> ExecutionResult:
        ...


class CapabilityAdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, CapabilityAdapter] = {}

    def register(self, adapter: CapabilityAdapter) -> None:
        self._adapters[adapter.key] = adapter

    def get(self, capability_key: str) -> CapabilityAdapter | None:
        return self._adapters.get(capability_key)

    def keys(self) -> list[str]:
        return sorted(self._adapters)
