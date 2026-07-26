from enum import StrEnum


class RuntimeStatus(StrEnum):
    ACTIVE = "active"
    INACTIVE = "inactive"
    DEGRADED = "degraded"


class ProviderKind(StrEnum):
    LLM = "llm"
    CAPABILITY = "capability"
    OBSERVATION = "observation"


class ConnectionStatus(StrEnum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    DEGRADED = "degraded"


class DeploymentStatus(StrEnum):
    ACTIVE = "active"
    PAUSED = "paused"
    FAILED = "failed"
    TERMINATED = "terminated"


class AgentStatus(StrEnum):
    RUNNING = "running"
    PAUSED = "paused"
    WAITING_FOR_CONTEXT = "waiting_for_context"
    WAITING_FOR_APPROVAL = "waiting_for_approval"
    DEGRADED = "degraded"
    BLOCKED = "blocked"
    TERMINATING = "terminating"
    TERMINATED = "terminated"


class AutonomyLevel(StrEnum):
    OBSERVE_ONLY = "observe_only"
    APPROVAL_REQUIRED = "approval_required"
    CONSTRAINED_AUTONOMY = "constrained_autonomy"


class FactStatus(StrEnum):
    CONFIRMED = "confirmed"
    DERIVED = "derived"
    PREDICTED = "predicted"
    CONFLICTING = "conflicting"
    UNKNOWN = "unknown"
    STALE = "stale"


class GoalStatus(StrEnum):
    ACTIVE = "active"
    COMPLETED = "completed"
    FAILED = "failed"
    PAUSED = "paused"


class PlanStatus(StrEnum):
    PROPOSED = "proposed"
    VALIDATED = "validated"
    ACTIVE = "active"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


class ActionStatus(StrEnum):
    PROPOSED = "proposed"
    POLICY_CHECK = "policy_check"
    APPROVAL_PENDING = "approval_pending"
    AUTHORIZED = "authorized"
    DISPATCHED = "dispatched"
    EXECUTING = "executing"
    VERIFICATION_PENDING = "verification_pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNCERTAIN = "uncertain"
    CANCELED = "canceled"


class OperationStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    RETRYING = "retrying"
    VERIFICATION_PENDING = "verification_pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNCERTAIN = "uncertain"
    CANCELED = "canceled"


class PolicyDecision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"
    REQUIRE_MORE_EVIDENCE = "require_more_evidence"
    ALLOW_WITH_CONSTRAINTS = "allow_with_constraints"


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"


class VerificationStatus(StrEnum):
    PENDING = "pending"
    VERIFIED = "verified"
    FAILED = "failed"
    UNCERTAIN = "uncertain"


class MemoryKind(StrEnum):
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    PROCEDURAL = "procedural"
    INSTITUTIONAL = "institutional"
