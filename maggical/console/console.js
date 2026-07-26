const apiBase = "/v1";

const state = {
  agents: [],
  activeAgentId: null,
  agentState: null,
  providerConnections: [],
  busy: false,
};

const $ = (id) => document.getElementById(id);

function setText(id, value) {
  $(id).textContent = value ?? "-";
}

function statusBadge(status) {
  const normalized = String(status ?? "unknown");
  return `<span class="badge ${normalized}">${normalized.replaceAll("_", " ")}</span>`;
}

function empty(label) {
  return `<div class="empty">${label}</div>`;
}

function formatTime(value) {
  if (!value) {
    return "-";
  }
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

async function api(path, options = {}) {
  const response = await fetch(`${apiBase}${path}`, {
    headers: { "Content-Type": "application/json", ...(options.headers ?? {}) },
    ...options,
  });
  if (!response.ok) {
    const body = await response.text();
    throw new Error(body || `${response.status} ${response.statusText}`);
  }
  return response.json();
}

function toast(message) {
  const node = $("toast");
  node.textContent = message;
  node.classList.add("visible");
  window.clearTimeout(toast.timer);
  toast.timer = window.setTimeout(() => node.classList.remove("visible"), 2600);
}

async function loadConsole() {
  if (state.busy) {
    return;
  }
  state.busy = true;
  try {
    const [
      health,
      overview,
      agents,
      providers,
      deployments,
      approvals,
      operations,
      verifications,
      audit,
      strategies,
      worker,
    ] =
      await Promise.all([
        api("/health"),
        api("/overview"),
        api("/agents"),
        api("/provider-connections?kind=llm"),
        api("/agent-deployments"),
        api("/approvals"),
        api("/operations"),
        api("/verifications"),
        api("/audit"),
        api("/verification/strategies"),
        api("/operations/worker/status"),
      ]);

    state.agents = agents;
    state.providerConnections = providers;
    state.activeAgentId = state.activeAgentId ?? agents[0]?.id ?? null;
    state.agentState = state.activeAgentId ? await api(`/agents/${state.activeAgentId}/state`) : null;

    renderMetrics(health, overview, operations);
    renderAgents();
    renderProviders();
    renderDeployments(deployments);
    renderApprovals(approvals);
    renderOperations(operations, worker);
    renderStrategies(strategies);
    renderAgentState();
    renderVerifications(verifications);
    renderAudit(audit);
  } catch (error) {
    toast(`Console refresh failed: ${error.message}`);
  } finally {
    state.busy = false;
  }
}

function renderMetrics(health, overview, operations) {
  setText("metricRuntime", health.status);
  setText("metricAgents", `${overview.running_agents}/${overview.agents}`);
  setText("metricApprovals", overview.pending_approvals);
  setText("metricOperations", operations.length);
}

function renderAgents() {
  $("agentsList").innerHTML =
    state.agents
      .map(
        (agent) => `
          <button type="button" class="agent-card ${agent.id === state.activeAgentId ? "active" : ""}"
            data-agent-id="${agent.id}">
            <div class="stack">
              <div class="row">
                <strong>${agent.name}</strong>
                ${statusBadge(agent.status)}
              </div>
              <span class="meta">${agent.environment_id}</span>
            </div>
          </button>
        `,
      )
      .join("") || empty("No agents");

  document.querySelectorAll("[data-agent-id]").forEach((button) => {
    button.addEventListener("click", async () => {
      state.activeAgentId = button.dataset.agentId;
      await loadConsole();
    });
  });
}

function renderProviders() {
  $("providersList").innerHTML =
    state.providerConnections
      .map(
        (provider) => `
          <article class="agent-card">
            <div class="stack">
              <div class="row">
                <strong>${provider.name}</strong>
                ${statusBadge(provider.status)}
              </div>
              <span class="meta">${provider.provider} · ${provider.default_model ?? "no default model"}</span>
              <button type="button" data-deploy-provider="${provider.id}">Deploy agent</button>
            </div>
          </article>
        `,
      )
      .join("") || empty("No LLM providers");

  document.querySelectorAll("[data-deploy-provider]").forEach((button) => {
    button.addEventListener("click", () => deployActiveAgent(button.dataset.deployProvider));
  });
}

function renderDeployments(deployments) {
  setText("deploymentCount", deployments.length);
  $("deploymentsList").innerHTML =
    deployments
      .map(
        (deployment) => `
          <article class="item">
            <div class="row">
              <div class="stack">
                <span class="item-title">${deployment.model}</span>
                <span class="meta">${deployment.id} · ${deployment.provider_connection_id}</span>
              </div>
              ${statusBadge(deployment.status)}
            </div>
            <div class="meta">Agent ${deployment.agent_id} · ${formatTime(deployment.updated_at)}</div>
            <div class="item-actions">
              ${
                deployment.status === "active"
                  ? `<button type="button" data-pause-deployment="${deployment.id}">Pause</button>`
                  : ""
              }
              ${
                deployment.status === "paused"
                  ? `<button type="button" data-resume-deployment="${deployment.id}">Resume</button>`
                  : ""
              }
              ${
                deployment.status !== "terminated"
                  ? `<button type="button" data-terminate-deployment="${deployment.id}">Terminate</button>`
                  : ""
              }
            </div>
          </article>
        `,
      )
      .join("") || empty("No deployments");

  document.querySelectorAll("[data-pause-deployment]").forEach((button) => {
    button.addEventListener("click", () => updateDeployment(button.dataset.pauseDeployment, "pause"));
  });
  document.querySelectorAll("[data-resume-deployment]").forEach((button) => {
    button.addEventListener("click", () => updateDeployment(button.dataset.resumeDeployment, "resume"));
  });
  document.querySelectorAll("[data-terminate-deployment]").forEach((button) => {
    button.addEventListener("click", () =>
      updateDeployment(button.dataset.terminateDeployment, "terminate"),
    );
  });
}

function renderApprovals(approvals) {
  const pending = approvals.filter((approval) => approval.status === "pending");
  setText("approvalCount", pending.length);
  $("approvalsList").innerHTML =
    approvals
      .map(
        (approval) => `
          <article class="item">
            <div class="row">
              <div class="stack">
                <span class="item-title">${approval.action_id}</span>
                <span class="meta">${approval.requested_reason}</span>
              </div>
              ${statusBadge(approval.status)}
            </div>
            <div class="meta">Agent ${approval.agent_id} · ${formatTime(approval.created_at)}</div>
            ${
              approval.status === "pending"
                ? `<div class="item-actions">
                    <button type="button" data-approve="${approval.id}">Approve</button>
                    <button type="button" data-reject="${approval.id}">Reject</button>
                  </div>`
                : ""
            }
          </article>
        `,
      )
      .join("") || empty("No approvals");

  document.querySelectorAll("[data-approve]").forEach((button) => {
    button.addEventListener("click", () => decideApproval(button.dataset.approve, "approve"));
  });
  document.querySelectorAll("[data-reject]").forEach((button) => {
    button.addEventListener("click", () => decideApproval(button.dataset.reject, "reject"));
  });
}

function renderOperations(operations, worker) {
  setText("workerStatus", worker.running ? "running" : "stopped");
  $("operationsList").innerHTML =
    operations
      .map(
        (operation) => `
          <article class="item">
            <div class="row">
              <div class="stack">
                <span class="item-title">${operation.operation_type}</span>
                <span class="meta">${operation.id} · attempt ${operation.attempt}/${operation.max_attempts}</span>
              </div>
              ${statusBadge(operation.status)}
            </div>
            <div class="meta">Action ${operation.action_id} · ${formatTime(operation.updated_at)}</div>
            <div class="item-actions">
              ${
                ["queued", "retrying"].includes(operation.status)
                  ? `<button type="button" data-run-operation="${operation.id}">Run</button>`
                  : ""
              }
              ${
                operation.status === "verification_pending"
                  ? `<button type="button" data-verify-action="${operation.action_id}">Verify</button>`
                  : ""
              }
            </div>
          </article>
        `,
      )
      .join("") || empty("No operations");

  document.querySelectorAll("[data-run-operation]").forEach((button) => {
    button.addEventListener("click", () => runOperation(button.dataset.runOperation));
  });
  document.querySelectorAll("[data-verify-action]").forEach((button) => {
    button.addEventListener("click", () => verifyAction(button.dataset.verifyAction));
  });
}

function renderStrategies(strategies) {
  const methods = strategies.registered_strategies ?? [];
  $("verificationStrategies").innerHTML =
    methods.map((method) => `<span class="badge active">${method}</span>`).join("") ||
    empty("No strategies");
}

function renderAgentState() {
  const snapshot = state.agentState;
  setText("activeAgentName", snapshot?.agent?.name ?? "none");
  if (!snapshot) {
    $("agentState").innerHTML = empty("No active agent");
    return;
  }

  $("agentState").innerHTML = `
    <article class="state-card">
      <strong>${snapshot.goals.length}</strong>
      <span class="meta">Goals</span>
    </article>
    <article class="state-card">
      <strong>${snapshot.world.length}</strong>
      <span class="meta">World facts</span>
    </article>
    <article class="state-card">
      <strong>${snapshot.recent_actions.length}</strong>
      <span class="meta">Recent actions</span>
    </article>
    <article class="state-card">
      <strong>${snapshot.capabilities.length}</strong>
      <span class="meta">Capabilities</span>
    </article>
  `;
}

function renderVerifications(verifications) {
  setText("verificationCount", verifications.length);
  $("verificationsList").innerHTML =
    verifications
      .map(
        (verification) => `
          <article class="item">
            <div class="row">
              <div class="stack">
                <span class="item-title">${verification.method}</span>
                <span class="meta">${verification.id} · action ${verification.action_id}</span>
              </div>
              ${statusBadge(verification.status)}
            </div>
            <div class="meta">confidence ${verification.confidence} · ${formatTime(verification.updated_at)}</div>
            ${
              verification.status === "pending"
                ? `<div class="item-actions">
                    <button type="button" data-confirm-verification="${verification.id}">Confirm</button>
                    <button type="button" data-fail-verification="${verification.id}">Fail</button>
                    <button type="button" data-uncertain-verification="${verification.id}">Uncertain</button>
                  </div>`
                : ""
            }
          </article>
        `,
      )
      .join("") || empty("No action verifications");

  document.querySelectorAll("[data-confirm-verification]").forEach((button) => {
    button.addEventListener("click", () =>
      decideVerification(button.dataset.confirmVerification, "confirm"),
    );
  });
  document.querySelectorAll("[data-fail-verification]").forEach((button) => {
    button.addEventListener("click", () => decideVerification(button.dataset.failVerification, "fail"));
  });
  document.querySelectorAll("[data-uncertain-verification]").forEach((button) => {
    button.addEventListener("click", () =>
      decideVerification(button.dataset.uncertainVerification, "mark-uncertain"),
    );
  });
}

function renderAudit(audit) {
  const recent = audit.slice(0, 12);
  setText("auditCount", audit.length);
  $("auditList").innerHTML =
    recent
      .map(
        (event) => `
          <article class="event">
            <span class="meta">${formatTime(event.created_at)}</span>
            <div class="stack">
              <span class="item-title">${event.event_type}</span>
              <span class="meta">${event.subject_type} · ${event.subject_id}</span>
            </div>
            <span class="meta">${event.actor_id ?? "system"}</span>
          </article>
        `,
      )
      .join("") || empty("No audit events");
}

async function decideApproval(approvalId, decision) {
  await api(`/approvals/${approvalId}/${decision}`, {
    method: "POST",
    body: JSON.stringify({
      decided_by: "usr_ops",
      reason: `Operator console ${decision}.`,
    }),
  });
  toast(`Approval ${decision}d`);
  await loadConsole();
}

async function deployActiveAgent(providerConnectionId) {
  if (!state.activeAgentId) {
    toast("No active agent selected");
    return;
  }
  await api(`/agents/${state.activeAgentId}/deployments`, {
    method: "POST",
    body: JSON.stringify({
      provider_connection_id: providerConnectionId,
      deployed_by: "usr_ops",
      runtime_config: { source: "operator_console" },
    }),
  });
  toast("Agent deployed");
  await loadConsole();
}

async function updateDeployment(deploymentId, action) {
  await api(`/agent-deployments/${deploymentId}/${action}`, { method: "POST" });
  toast(`Deployment ${action}d`);
  await loadConsole();
}

async function runOperation(operationId) {
  await api(`/operations/${operationId}/run`, { method: "POST" });
  toast("Operation advanced");
  await loadConsole();
}

async function verifyAction(actionId) {
  await api(`/actions/${actionId}/verify`, { method: "POST" });
  toast("Verification checked");
  await loadConsole();
}

async function decideVerification(verificationId, decision) {
  await api(`/verifications/${verificationId}/${decision}`, {
    method: "POST",
    body: JSON.stringify({
      decided_by: "usr_ops",
      reason: `Operator console marked verification ${decision}.`,
      evidence: { source: "operator_console" },
      confidence: decision === "confirm" ? 0.98 : 0.7,
    }),
  });
  toast("Verification updated");
  await loadConsole();
}

async function createDemoAction(kind) {
  const routePayload = {
    agent_id: "agt_infra_jlm",
    goal_id: "goal_delivery_continuity",
    capability: "route.update",
    input: { route_id: "route_82", detour: "King George corridor" },
    expected_outcome: { type: "delivery_delay_reduced", target: "under_15_minutes" },
    idempotency_key: `console-route-${Date.now()}`,
    estimated_cost: 100,
  };
  const trafficPayload = {
    agent_id: "agt_infra_jlm",
    goal_id: "goal_delivery_continuity",
    capability: "traffic.query",
    input: { area: "city-center" },
    expected_outcome: { type: "traffic_context_returned" },
    idempotency_key: `console-traffic-${Date.now()}`,
  };
  const evidencePayload = {
    agent_id: "agt_infra_jlm",
    goal_id: "goal_delivery_continuity",
    capability: "traffic.query",
    input: { area: "evidence-gated" },
    expected_outcome: {
      type: "traffic_context_returned.evidence",
      requires_followup_observation: true,
    },
    idempotency_key: `console-evidence-${Date.now()}`,
  };
  const payloads = { route: routePayload, traffic: trafficPayload, evidence: evidencePayload };
  await api("/actions/propose", {
    method: "POST",
    body: JSON.stringify(payloads[kind]),
  });
  toast("Action proposed");
  await loadConsole();
}

$("refreshButton").addEventListener("click", loadConsole);
$("runNextButton").addEventListener("click", async () => {
  try {
    await api("/operations/run-next", { method: "POST" });
    toast("Next operation advanced");
  } catch (error) {
    toast("No queued operation");
  }
  await loadConsole();
});
$("demoRouteButton").addEventListener("click", () => createDemoAction("route"));
$("demoTrafficButton").addEventListener("click", () => createDemoAction("traffic"));
$("demoEvidenceButton").addEventListener("click", () => createDemoAction("evidence"));

loadConsole();
