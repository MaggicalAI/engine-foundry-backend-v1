# Maggical Runtime

Maggical is a governed execution layer between AI agents and the physical world.

This repo starts with a Python/FastAPI modular monolith shaped around the V1 runtime loop:

```text
Observe -> Interpret -> Update world state -> Plan -> Authorize -> Act -> Verify -> Remember
```

The first slice provides runtime-native API primitives instead of a vertical-specific dashboard model:

- Organizations, environments, entities, observations, world state
- Agents, goals, plans, capabilities, policies
- Provider connections and agent deployments
- Actions, operations, approvals, verification, memory and audit events
- Seeded Jerusalem infrastructure reference workflow data

## Run locally

By default the runtime persists to SQLite at `.maggical/runtime.db`, which is useful for local development.

```powershell
python -m uvicorn maggical.app:app --reload --port 8000
```

API docs:

```text
http://127.0.0.1:8000/docs
```

Operator console:

```text
http://127.0.0.1:8000/console
```

## Database

For PostgreSQL, set `MAGGICAL_DATABASE_URL` before running migrations or starting the API:

```powershell
$env:MAGGICAL_DATABASE_URL = "postgresql+psycopg://maggical:maggical@localhost:5432/maggical"
python -m alembic upgrade head
python -m uvicorn maggical.app:app --reload --port 8000
```

Local development auto-creates tables when `MAGGICAL_AUTO_CREATE_TABLES=true`. For managed PostgreSQL environments, run Alembic migrations and set `MAGGICAL_AUTO_CREATE_TABLES=false`.

If a local SQLite database was created before migrations were introduced, stamp and upgrade it once:

```powershell
python -m alembic stamp 0001_runtime_records
python -m alembic upgrade head
```

## Runtime Operations

Action dispatch creates a durable `Operation` record. API requests enqueue work; a runner advances queued or retrying operations:

```text
queued -> running -> verification_pending -> succeeded | failed | uncertain
```

Recoverable provider errors can move an operation to `retrying`. Timeouts and ambiguous provider states become `uncertain` instead of being collapsed into ordinary failure.

By default the API starts a lightweight background operation worker. Disable it or tune the interval with:

```powershell
$env:MAGGICAL_OPERATION_WORKER_ENABLED = "false"
$env:MAGGICAL_OPERATION_WORKER_INTERVAL_SECONDS = "1.0"
```

Useful endpoints:

```text
GET /v1/operations
GET /v1/operations/{operation_id}
GET /v1/operations/worker/status
POST /v1/operations/run-next
POST /v1/operations/{operation_id}/run
```

## Capability Adapters

Operations execute through a capability adapter registry instead of hardcoded provider logic. The default local registry includes:

```text
traffic.query -> maggical.dev_adapter.traffic
route.update -> maggical.dev_adapter.routes
```

Useful endpoint:

```text
GET /v1/capabilities/adapters
```

If a capability has no registered adapter, its operation fails with `adapter_not_found` and the action is marked `failed`.

## Operator Provider Connections

Operators connect model/provider accounts through credential references, then deploy agents against a selected connection and model. The runtime stores only a `credential_ref`, not raw provider secrets.

Infra Engine should pass operator context on V1 requests:

```text
X-Operator-Id: usr_ops
X-Organization-Id: org_demo
```

Local development defaults to the seeded demo operator if those headers are omitted.

Useful endpoints:

```text
GET /v1/operator/context
GET /v1/operator/dashboard
GET /v1/provider-connections
POST /v1/provider-connections
GET /v1/provider-connections/{connection_id}
PATCH /v1/provider-connections/{connection_id}
GET /v1/provider-connections/{connection_id}/health
POST /v1/agents/{agent_id}/deployments
GET /v1/agent-deployments
GET /v1/agent-deployments/{deployment_id}
POST /v1/agent-deployments/{deployment_id}/pause
POST /v1/agent-deployments/{deployment_id}/resume
POST /v1/agent-deployments/{deployment_id}/terminate
```

Provider health validates the credential reference through a resolver abstraction without returning raw secret values. `secret://` references represent an external secret manager; `env://NAME` references are checked against local environment variables.

## Verification Strategies

Verification is strategy-driven by each capability's `verification_method`.

Default strategies:

```text
provider_confirmation
subsequent_observation
human_confirmation
```

Provider confirmation can verify from an execution receipt. Subsequent-observation verification can remain pending until matching world evidence arrives, then `POST /v1/actions/{action_id}/verify` can complete the action and operation.

Useful endpoints:

```text
GET /v1/verification/strategies
GET /v1/verifications
GET /v1/verifications/{verification_id}
POST /v1/verifications/{verification_id}/confirm
POST /v1/verifications/{verification_id}/fail
POST /v1/verifications/{verification_id}/mark-uncertain
POST /v1/actions/{action_id}/verify
GET /v1/actions/{action_id}/verification
```

## Jerusalem City Intelligence

The city intelligence layer gives agents an evidence-backed, versioned context for Jerusalem
neighborhoods and a deterministic investment scenario engine. It is designed as a separate
domain layer over the runtime's existing source, observation, world-state, policy, and audit
primitives.

```text
source connector -> idempotent ingestion batch -> raw observation + metric snapshot
-> neighborhood context -> locked scenario snapshot -> financial cases -> governed agent action
```

The API accepts replay-safe ingestion batches of up to 1,000 metrics. A connector must use a
stable `source_id` and `idempotency_key`; replays return the existing batch instead of creating
duplicate facts. Each metric preserves its source, observation time, evidence URI, confidence,
unit, and dimensions.

Initial endpoints:

```text
POST /v1/city/neighborhoods
GET  /v1/city/environments/{environment_id}/neighborhoods
GET  /v1/city/neighborhoods/{neighborhood_id}/context
POST /v1/city/ingestion
POST /v1/city/scenarios
GET  /v1/city/environments/{environment_id}/scenarios
GET  /v1/city/scenarios/{scenario_id}
```

`POST /v1/city/scenarios` stores the model version and complete city-context snapshot with each
result. The first model calculates annual cash flow, NPV, IRR, total return, and base/upside/
downside cases. It can use the latest `market.annual_growth_rate` metric only when it is supplied
as a ratio. It is decision support, not an autonomous investment execution system.

Agents can call the registered `city.context.query` and `finance.scenario.simulate` capabilities.
The scenario capability is medium risk, so the existing policy/approval flow remains in control.

For high-volume production ingestion, keep this API contract but place connectors behind a queue
and stream processor, write raw evidence to object storage, and send normalized metric batches to
this runtime. This separates millions of source events from the transactional decision and audit
path without changing agent-facing semantics.

## Test

```powershell
python -m pytest
```
