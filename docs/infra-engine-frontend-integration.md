# Infra Engine Frontend Integration Contract

This document describes exactly what the current `agent-foundry-main` frontend needs in order to connect to the Maggical Runtime V1 backend.

Frontend inspected from:

```text
C:\Users\netan\Downloads\agent-foundry-main.zip
```

Backend repository:

```text
https://github.com/MaggicalAI/engine-foundry-backend-v1.git
```

## Current Frontend State

The frontend is a Vite/TanStack Router React app.

Important files:

```text
src/routes/index.tsx
src/routes/agents.tsx
src/routes/agents.deploy.tsx
src/routes/agents.$agentId.tsx
src/routes/operations.tsx
src/routes/approvals.tsx
src/routes/audit.tsx
src/routes/settings.tsx
src/components/AppShell.tsx
```

The frontend already has the right product sections, but most data is currently static arrays inside route files. There is no shared Maggical API client yet.

## Backend Base URL

Local development:

```text
http://127.0.0.1:8000
```

Production/staging should be configured through an environment variable:

```text
VITE_MAGGICAL_API_BASE_URL=https://<backend-host>
```

The backend already allows CORS for:

```text
https://infra-engine.lovable.app
http://localhost:3000
http://localhost:5173
http://127.0.0.1:5173
```

## Operator Headers

Every frontend API request should include:

```text
X-Operator-Id: usr_ops
X-Organization-Id: org_demo
```

For local/demo V1, these can be hardcoded defaults. Later they should come from auth/session state.

## Add These Frontend Files

Create:

```text
src/lib/maggical-api.ts
src/lib/maggical-types.ts
src/hooks/useMaggicalDashboard.ts
```

### `src/lib/maggical-api.ts`

Responsibilities:

```text
- Resolve API base URL from VITE_MAGGICAL_API_BASE_URL
- Attach operator headers
- Wrap fetch()
- Throw useful errors on non-2xx responses
- Export typed helper methods
```

Required methods:

```text
getOperatorDashboard()
getOperatorContext()
listProviderConnections()
createProviderConnection(payload)
getProviderConnectionHealth(connectionId)
listAgentDeployments()
createAgentDeployment(agentId, payload)
pauseAgentDeployment(deploymentId)
resumeAgentDeployment(deploymentId)
terminateAgentDeployment(deploymentId)
listApprovals()
approveApproval(approvalId, payload)
rejectApproval(approvalId, payload)
listOperations()
runNextOperation()
runOperation(operationId)
listVerifications()
confirmVerification(verificationId, payload)
failVerification(verificationId, payload)
markVerificationUncertain(verificationId, payload)
listAuditEvents()
getAgentState(agentId)
```

### `src/lib/maggical-types.ts`

Mirror the backend response models used by the UI:

```text
OperatorDashboard
OperatorContext
Overview
Agent
ProviderConnection
AgentDeployment
Approval
Operation
Verification
AuditEvent
AgentState
```

For V1, these can be handwritten TypeScript types. Later, generate them from OpenAPI.

### `src/hooks/useMaggicalDashboard.ts`

Use `@tanstack/react-query`, which is already installed.

Required hooks:

```text
useOperatorDashboard()
useProviderConnectionHealth(connectionId)
useAgentState(agentId)
useApprovals()
useOperations()
useVerifications()
useAuditEvents()
```

Use query invalidation after mutations.

## First Endpoint To Wire

The first frontend call should be:

```text
GET /v1/operator/dashboard
```

This single endpoint returns:

```text
context
overview
provider_connections
deployments
agents
pending_approvals
pending_verifications
active_operations
recent_audit_events
```

This should replace the static arrays in:

```text
src/routes/index.tsx
src/routes/agents.tsx
src/routes/operations.tsx
src/routes/approvals.tsx
src/routes/audit.tsx
```

## Route Mapping

### Overview

File:

```text
src/routes/index.tsx
```

Replace:

```text
const metrics = [...]
const operations = [...]
```

With:

```text
useOperatorDashboard()
```

Map metrics:

```text
Agents Running       -> dashboard.overview.running_agents
Pending Approvals    -> dashboard.overview.pending_approvals
Operations           -> sum(dashboard.overview.operations_by_status)
Environments         -> dashboard.overview.environments
Provider Connections -> dashboard.provider_connections.length
Deployments          -> dashboard.deployments.length
```

Recent operations:

```text
dashboard.active_operations
```

### Agents

File:

```text
src/routes/agents.tsx
```

Replace static:

```text
const agents = [...]
```

With:

```text
dashboard.agents
```

Map:

```text
agent.name           -> display name
agent.id             -> identifier
agent.status         -> StatusPill
agent.environment_id -> environment text
agent.updated_at     -> last active approximation
```

Keep link target:

```text
/agents/$agentId
```

### Agent Detail

File:

```text
src/routes/agents.$agentId.tsx
```

Current file contains rich static agent definitions.

For V1 backend connection:

```text
GET /v1/agents/{agent_id}/state
```

Map:

```text
state.agent
state.environment
state.goals
state.world
state.recent_actions
state.recent_operations
state.pending_approvals
state.memories
state.capabilities
```

Important: keep the current rich layout, but populate available values from `AgentState`. Any sections not supported by backend yet should show empty states, not static finance placeholders.

### Deploy Agent

File:

```text
src/routes/agents.deploy.tsx
```

This page is currently a multi-step static wizard. It should be connected in two phases.

Phase 1, use existing seeded agent:

```text
GET /v1/operator/dashboard
POST /v1/agents/{agent_id}/deployments
```

The model step should load:

```text
dashboard.provider_connections
```

Deployment payload:

```json
{
  "provider_connection_id": "prv_demo_llm",
  "model": "gpt-5",
  "deployed_by": "usr_ops",
  "runtime_config": {
    "source": "infra_engine",
    "autonomy": "approval_required",
    "max_parallel_operations": 2
  }
}
```

Phase 2, create agent before deployment:

```text
POST /v1/agents
POST /v1/agents/{agent_id}/goals
POST /v1/agents/{agent_id}/deployments
```

Backend already supports these endpoints, but the deploy wizard should start with Phase 1 for fastest V1 integration.

### Operations

File:

```text
src/routes/operations.tsx
```

Replace:

```text
const ops = [...]
```

With:

```text
GET /v1/operations
```

Actions:

```text
POST /v1/operations/run-next
POST /v1/operations/{operation_id}/run
```

Map:

```text
operation.operation_type -> Operation
operation.id             -> ID
operation.agent_id       -> Agent
operation.status         -> StatusPill
operation.input          -> Input
operation.receipt/error  -> Output
operation.updated_at     -> Time
```

### Approvals

File:

```text
src/routes/approvals.tsx
```

Replace:

```text
const items = [...]
```

With:

```text
GET /v1/approvals?status=pending
```

Buttons:

```text
POST /v1/approvals/{approval_id}/approve
POST /v1/approvals/{approval_id}/reject
```

Payload:

```json
{
  "decided_by": "usr_ops",
  "reason": "Approved from Infra Engine."
}
```

After mutation:

```text
invalidate /v1/operator/dashboard
invalidate /v1/approvals
invalidate /v1/operations
```

### Verification Queue

There is no dedicated frontend route yet. Add one.

Create:

```text
src/routes/verifications.tsx
```

Also add it to `src/components/AppShell.tsx` navigation.

Use:

```text
GET /v1/verifications?status=pending
POST /v1/verifications/{verification_id}/confirm
POST /v1/verifications/{verification_id}/fail
POST /v1/verifications/{verification_id}/mark-uncertain
```

Payload:

```json
{
  "decided_by": "usr_ops",
  "reason": "Confirmed from Infra Engine.",
  "evidence": {
    "source": "infra_engine"
  },
  "confidence": 0.98
}
```

### Audit

File:

```text
src/routes/audit.tsx
```

Replace:

```text
const entries = [...]
```

With:

```text
GET /v1/audit
```

Map:

```text
event.created_at   -> Time
event.actor_id     -> Actor
event.event_type   -> Event
event.subject_type -> Subject type
event.subject_id   -> Subject ID
event.payload      -> Detail
```

### Settings

File:

```text
src/routes/settings.tsx
```

Use:

```text
GET /v1/operator/context
GET /v1/organizations
GET /v1/provider-connections
```

Show:

```text
Organization ID
Operator ID
Roles
Connected providers
Default environment
```

## Provider Connection UI

The frontend needs a provider connection form, likely in:

```text
src/routes/settings.tsx
```

Or as a new route:

```text
src/routes/settings.providers.tsx
```

POST:

```text
/v1/provider-connections
```

Payload:

```json
{
  "name": "OpenAI Production",
  "kind": "llm",
  "provider": "openai",
  "credential_ref": "secret://org_demo/openai/api-key",
  "default_model": "gpt-5",
  "allowed_models": ["gpt-5", "gpt-5-mini"],
  "metadata": {
    "source": "infra_engine"
  }
}
```

Important: the frontend should never ask the backend to return a raw key. It should send or select a credential reference.

Health check:

```text
GET /v1/provider-connections/{connection_id}/health
```

Use returned fields:

```text
credential_resolvable
credential_backend
credential_reason
healthy
status
```

## Status Mapping

Use these status-to-tone mappings:

```text
running, active, connected, succeeded, verified, approved -> success
queued, retrying, verification_pending, approval_pending, pending -> warning
executing, dispatched -> info
paused, disconnected, canceled -> muted
failed, uncertain, degraded, rejected, terminated -> danger
```

## Minimum V1 End-to-End Demo

The frontend should support this exact flow:

1. Load dashboard:

```text
GET /v1/operator/dashboard
```

2. Show seeded agent:

```text
agt_infra_jlm
```

3. Show seeded provider:

```text
prv_demo_llm
```

4. Deploy the agent:

```text
POST /v1/agents/agt_infra_jlm/deployments
```

5. Show deployment in the dashboard and deployments list.

6. Trigger demo action from backend/local console or add a frontend test action button later.

7. Approve pending action:

```text
POST /v1/approvals/{approval_id}/approve
```

8. Run operation:

```text
POST /v1/operations/{operation_id}/run
```

9. Resolve verification if pending:

```text
POST /v1/verifications/{verification_id}/confirm
```

10. Show audit timeline:

```text
GET /v1/audit
```

## Missing Backend Features For Later

Do not block V1 frontend integration on these. They are next-phase backend work:

```text
Real auth/session provider
Real secret manager integration
LLM provider execution
Real external capability adapters
WebSocket/SSE live updates
Agent creation from full deployment wizard
Frontend-generated action proposal form
Webhook/API key management
OpenAPI-generated TypeScript client
Production deployment infrastructure
```

## Implementation Order

Do this in order:

1. Add `VITE_MAGGICAL_API_BASE_URL`.
2. Add `src/lib/maggical-types.ts`.
3. Add `src/lib/maggical-api.ts`.
4. Wrap app with `QueryClientProvider` if not already present.
5. Add `useOperatorDashboard()`.
6. Replace static data in `src/routes/index.tsx`.
7. Replace static data in `src/routes/agents.tsx`.
8. Wire `src/routes/agents.deploy.tsx` to provider connections and deployment POST.
9. Wire `src/routes/approvals.tsx` approve/reject buttons.
10. Wire `src/routes/operations.tsx` operation list/run buttons.
11. Add `src/routes/verifications.tsx`.
12. Wire `src/routes/audit.tsx`.
13. Add empty/loading/error states for every API-backed page.
14. Deploy frontend with backend URL configured.

