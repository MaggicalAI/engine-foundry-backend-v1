from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


OUT = Path("docs/Maggical_Jerusalem_Intelligence_Blueprint.docx")
NAVY = "0B2545"
BLUE = "2E74B5"
PALE = "E8EEF5"
LIGHT = "F4F6F9"
GRAY = "5B6573"
RED = "9B1C1C"


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    tc_pr.append(shading)


def set_cell_margins(cell, top=80, start=120, bottom=80, end=120):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for side, value in {"top": top, "start": start, "bottom": bottom, "end": end}.items():
        node = tc_mar.find(qn(f"w:{side}"))
        if node is None:
            node = OxmlElement(f"w:{side}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_table_widths(table, widths):
    table.autofit = False
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table_pr = table._tbl.tblPr
    tbl_w = table_pr.first_child_found_in("w:tblW")
    if tbl_w is None:
        tbl_w = OxmlElement("w:tblW")
        table_pr.append(tbl_w)
    tbl_w.set(qn("w:w"), "9360")
    tbl_w.set(qn("w:type"), "dxa")
    grid = table._tbl.tblGrid
    for grid_col, width in zip(grid.gridCol_lst, widths, strict=True):
        grid_col.set(qn("w:w"), str(width))
    for row in table.rows:
        for cell, width in zip(row.cells, widths, strict=True):
            cell.width = Inches(width / 1440)
            tc_w = cell._tc.tcPr.tcW
            tc_w.set(qn("w:w"), str(width))
            tc_w.set(qn("w:type"), "dxa")
            set_cell_margins(cell)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def set_font(run, size=11, bold=False, color="000000", italic=False):
    run.font.name = "Calibri"
    run._element.rPr.rFonts.set(qn("w:ascii"), "Calibri")
    run._element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = RGBColor.from_string(color)


def add_para(doc, text="", size=11, bold=False, color="000000", after=6, before=0, italic=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(after)
    p.paragraph_format.space_before = Pt(before)
    p.paragraph_format.line_spacing = 1.1
    run = p.add_run(text)
    set_font(run, size=size, bold=bold, color=color, italic=italic)
    return p


def add_heading(doc, text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(16 if level == 1 else 10)
    p.paragraph_format.space_after = Pt(7 if level == 1 else 5)
    p.paragraph_format.keep_with_next = True
    run = p.add_run(text)
    set_font(run, size={1: 16, 2: 13, 3: 12}[level], bold=True, color=BLUE if level < 3 else NAVY)
    return p


def add_bullets(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Bullet")
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.1
        run = p.add_run(item)
        set_font(run, size=10.5)


def add_numbered(doc, items):
    for item in items:
        p = doc.add_paragraph(style="List Number")
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.1
        run = p.add_run(item)
        set_font(run, size=10.5)


def add_table(doc, headers, rows, widths):
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    set_table_widths(table, widths)
    for cell, header in zip(table.rows[0].cells, headers, strict=True):
        set_cell_shading(cell, PALE)
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run(header)
        set_font(run, size=9.5, bold=True, color=NAVY)
    for row in rows:
        cells = table.add_row().cells
        for cell, value in zip(cells, row, strict=True):
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            run = p.add_run(str(value))
            set_font(run, size=9.2)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return table


def add_callout(doc, label, text, color=LIGHT):
    table = doc.add_table(rows=1, cols=1)
    set_table_widths(table, [9360])
    cell = table.cell(0, 0)
    set_cell_shading(cell, color)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    r = p.add_run(f"{label}: ")
    set_font(r, size=10.5, bold=True, color=NAVY)
    r = p.add_run(text)
    set_font(r, size=10.5, color="1F2937")
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_footer(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r = p.add_run("Maggical | Jerusalem Intelligence Blueprint | Confidential working draft")
    set_font(r, size=8.5, color=GRAY)


def page_break(doc):
    doc.add_page_break()


def build():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.85)
    section.bottom_margin = Inches(0.75)
    section.left_margin = Inches(0.9)
    section.right_margin = Inches(0.9)
    section.header_distance = Inches(0.35)
    section.footer_distance = Inches(0.35)
    add_footer(section)

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(5)
    r = p.add_run("MAGGICAL")
    set_font(r, size=11, bold=True, color=BLUE)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(7)
    r = p.add_run("Jerusalem Intelligence Engine")
    set_font(r, size=27, bold=True, color=NAVY)
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(22)
    r = p.add_run("Product, Data, AI/ML, and Infrastructure Blueprint")
    set_font(r, size=14, color=GRAY)
    add_callout(
        doc,
        "North-star outcome",
        "Companies deploy governed agents that understand a living model of Jerusalem, simulate financial decisions against explicit evidence, and take only approved next steps.",
    )
    add_para(doc, "Prepared for Maggical V1 planning | July 2026", size=10, color=GRAY, after=18)
    add_heading(doc, "Executive Summary", 1)
    add_para(
        doc,
        "Maggical is evolving from a governed runtime for real-world agents into a decision platform. The Jerusalem Intelligence Engine is the first vertical: a continuously updated city model that agents can query, reason over, and use to run reproducible investment scenarios. The product does not ask an LLM to guess whether to invest. It combines sourced city context, deterministic financial models, scenario analysis, policy controls, human approval, and complete auditability.",
    )
    add_table(doc, ["Now", "Next", "Breakthrough"], [
        ["Governed agent runtime, operator console, city context, and initial scenarios.", "Trusted connectors, production cloud, decision packages, and a Jerusalem Investment Analyst.", "A multi-city intelligence fabric where agents reason from evidence, learn from outcomes, and operate within enterprise controls."],
    ], [3120, 3120, 3120])
    page_break(doc)

    add_heading(doc, "1. What Exists Today", 1)
    add_para(doc, "The current V1 already contains a meaningful operating foundation. It is not yet a complete financial intelligence company, but the core governed-runtime and Jerusalem decision primitives are implemented.")
    add_table(doc, ["Layer", "What exists", "Why it matters"], [
        ["Operator control plane", "Infra Engine frontend: dashboard, agents, provider connections, deployments, approvals, operations, verifications, audit, City Intelligence, and Scenarios.", "Operators can configure and govern agents from one surface."],
        ["Runtime", "FastAPI runtime loop: Observe -> Interpret -> Update world state -> Plan -> Authorize -> Act -> Verify -> Remember.", "Makes agent work observable and governed rather than opaque."],
        ["Data foundation", "Sources, observations, world assertions, entities, environments, audit events, and confidence metadata.", "Provides a common evidence model for physical-world and economic context."],
        ["City engine", "Jerusalem neighborhoods; idempotent city metric ingestion; context freshness, source count, and confidence; versioned snapshots.", "Agents can reason from a current, attributable city context."],
        ["Finance engine", "Deterministic annual cash-flow, NPV, IRR, total return, base/upside/downside scenarios, and recommendation logic.", "Separates financial math from LLM narrative."],
        ["Governance", "Policies, approval gates, operation lifecycle, verification, memory, durable audit trail, and deployment controls.", "Keeps consequential agent actions under accountable control."],
    ], [1680, 4200, 3480])
    add_heading(doc, "Current proof", 2)
    add_bullets(doc, [
        "A source batch can update a neighborhood metric without duplicate facts when replayed with the same source and idempotency key.",
        "Katamon context can be queried by an agent through the city.context.query capability.",
        "A $30M Katamon scenario creates a durable model result with a frozen city-context snapshot and three financial cases.",
        "The initial finance.scenario.simulate capability is medium risk and can remain behind the existing policy and approval flow.",
    ])
    add_callout(doc, "Important boundary", "Seeded metrics demonstrate the engine contract. They are not market-grade financial data. Production recommendations require licensed or authoritative sources, data-quality controls, and domain validation.", "FFF8E8")
    page_break(doc)

    add_heading(doc, "2. Product Architecture", 1)
    add_para(doc, "The product should be designed as four cooperating planes. This keeps high-volume data ingestion separate from decision making, and decision making separate from agent execution.")
    add_table(doc, ["Plane", "Responsibilities", "Primary systems"], [
        ["Data plane", "Acquire, validate, normalize, deduplicate, time-stamp, and retain raw evidence and derived metrics.", "Connectors, queue, object storage, stream processing, geospatial/warehouse stores."],
        ["Intelligence plane", "Build neighborhood context, features, market signals, forecasts, causal evidence, and uncertainty estimates.", "Feature store, model registry, vector/evidence retrieval, geospatial analytics, ML services."],
        ["Decision plane", "Run financial models, simulations, policy checks, recommendations, and scenario comparison.", "Scenario engine, rules, optimization, model serving, decision-package service."],
        ["Control plane", "Deploy agents, assign permissions, connect LLM providers, approve actions, monitor operations, and audit every result.", "Infra Engine, Maggical Runtime, identity, secrets, audit, observability."],
    ], [1650, 4600, 3110])
    add_heading(doc, "Agent decision flow", 2)
    add_numbered(doc, [
        "An operator deploys a city-aware agent with an approved provider connection and policy set.",
        "The agent requests a neighborhood context, receiving only normalized metrics plus source, freshness, and confidence information.",
        "The agent structures an investment question into explicit financial assumptions; it does not silently invent inputs.",
        "The scenario engine locks the context snapshot and model version, then calculates comparable cases.",
        "The agent produces a decision package: recommendation, explanation, evidence, risks, uncertainty, and requested next step.",
        "A policy determines whether the next step is allowed, needs evidence, or requires human approval. All outcomes are audited.",
    ])
    page_break(doc)

    add_heading(doc, "3. Jerusalem Data and Intelligence Roadmap", 1)
    add_para(doc, "Jerusalem should be modeled as a living, time-aware knowledge system, not a one-time dashboard. Start with a narrow commercial objective and expand data coverage only when it materially improves a supported decision.")
    add_table(doc, ["Domain", "Initial entities and metrics", "Future expansion"], [
        ["Geography", "Neighborhoods, parcels/projects, zoning areas, transit corridors, comparable zones.", "Full boundary hierarchy, parcel geometry, access and catchment analysis."],
        ["Market", "Price/rent indicators, vacancy, transaction volume, inventory, annual growth, yield assumptions.", "Micro-market models, comparable matching, forecast distributions, liquidity indicators."],
        ["Development", "Permits, construction activity, planned infrastructure, land use, project timelines.", "Permit likelihood, construction delay forecasting, supply-pipeline impacts."],
        ["Demand", "Population and household trends, employment, tourism, mobility, business activity.", "Segment-level demand, origin-destination flows, demand shocks and causal drivers."],
        ["Risk", "Source freshness, confidence, policy constraints, regulatory flags, data conflicts.", "Political/security exposure, climate, infrastructure resilience, market anomaly detection."],
    ], [1550, 3900, 3910])
    add_heading(doc, "Source strategy", 2)
    add_bullets(doc, [
        "Classify every source by authority, license, refresh expectation, geography, schema, cost, and allowed commercial use.",
        "Keep raw payloads and immutable provenance outside the transactional runtime; store a reference hash and source URI with normalized metrics.",
        "Use source-specific validators, schema versioning, idempotency keys, conflict detection, and quarantine queues for malformed records.",
        "Never permit an agent to treat unverified web text as financial truth. Low-trust evidence may guide research but should not alter model inputs without policy-approved validation.",
    ])
    add_heading(doc, "Data quality contract", 2)
    add_table(doc, ["Requirement", "Implementation"], [
        ["Provenance", "Every metric links to source ID, evidence URI or object reference, observation time, ingestion time, schema version, and transformation version."],
        ["Freshness", "Metric-specific staleness windows; city context reports freshness score and the timestamp of each value."],
        ["Confidence", "Combine source reliability, validation checks, recency, corroboration, and anomaly score. Preserve component scores, not only one opaque number."],
        ["Conflict", "Retain competing values. Resolve by transparent rules or show uncertainty; do not overwrite history."],
        ["Reproducibility", "Every scenario locks exact feature values, model version, assumptions, and source references."],
    ], [2150, 7210])
    page_break(doc)

    add_heading(doc, "4. Decision and Simulation Engine", 1)
    add_para(doc, "The simulation engine is the product's economic core. It must stay deterministic, testable, explainable, and versioned. LLMs help gather inputs and communicate conclusions; they do not replace the model.")
    add_table(doc, ["Component", "V1", "Mature capability"], [
        ["Financial model", "Cash flow, revenue, occupancy, operating costs, discount rate, exit value, NPV, IRR.", "Asset-class templates, financing structures, taxes, staged capital, construction timing, waterfall economics."],
        ["Scenario analysis", "Base, upside, downside shocks and city growth adjustment.", "Monte Carlo distributions, correlated shocks, macro scenarios, event-driven simulations."],
        ["Recommendation", "Transparent threshold-based recommendation with confidence/freshness checks.", "Portfolio optimization, risk-adjusted ranking, constraints, explainable trade-offs."],
        ["Validation", "Unit tests and frozen context snapshots.", "Backtesting against realized outcomes, calibration monitoring, human review feedback loops."],
    ], [1850, 3750, 3760])
    add_heading(doc, "Required decision package", 2)
    add_bullets(doc, [
        "Question and company objective: for example, assess a $30M residential investment in Katamon over five years.",
        "Assumptions: every monetary, timing, financing, and market assumption shown explicitly with units and ownership.",
        "Evidence: city-context snapshot, sources, source quality, freshness, conflicts, and missing-data warnings.",
        "Outcomes: cash flows, NPV, IRR, total return, sensitivities, base/upside/downside and later probability distributions.",
        "Recommendation: advance to due diligence, hold for risk review, collect more evidence, or do not advance. Never automatic capital deployment.",
        "Governance: policy decision, approver, audit record, version IDs, and traceable next action.",
    ])
    add_callout(doc, "Design principle", "Every result must be reproducible months later. A user must be able to answer: what did the system know, which model ran, what assumptions were accepted, and who approved the next step?", "EAF2F8")
    page_break(doc)

    add_heading(doc, "5. AI and ML Needed for Breakthrough Performance", 1)
    add_para(doc, "The breakthrough is not one large model. It is a system where specialized models, grounded retrieval, deterministic finance, and governance cooperate. Build capability in the order below; do not start with expensive custom model training before reliable data and evaluation exist.")
    add_table(doc, ["Capability", "Purpose", "When to add"], [
        ["Grounded LLM orchestration", "Turn operator questions into structured queries, assumptions, and decision narratives while citing retrieved evidence.", "Now. Use provider-agnostic models with strict tool calling and schema validation."],
        ["Entity resolution and geocoding", "Map changing source labels, addresses, projects, and neighborhood names to canonical city entities.", "Early. Critical for joining multiple sources correctly."],
        ["Information extraction", "Extract permits, development events, transactions, and market signals from documents into reviewed schemas.", "Early, with confidence, citations, and human review queues."],
        ["Forecasting", "Predict rents, prices, demand, vacancy, construction delay, and other time-series outcomes with uncertainty.", "After sufficient historical data and a benchmark dataset exist."],
        ["Causal and geospatial modeling", "Estimate how a new transit line, zoning change, or investment influences a neighborhood rather than merely correlating signals.", "After data coverage and domain partnerships are strong."],
        ["Optimization", "Recommend allocation across projects/neighborhoods under budget, risk, policy, and liquidity constraints.", "After scenario models and customer objectives are validated."],
        ["Learning from outcomes", "Compare forecasts and recommendations to realized decisions and outcomes; recalibrate models and policies.", "Always on once customers begin using decision packages."],
    ], [2000, 4700, 2660])
    add_heading(doc, "AI safety and evaluation requirements", 2)
    add_bullets(doc, [
        "Tool-only access to city and financial data. The LLM should request typed capabilities, not directly modify model values or database records.",
        "Structured outputs with schemas, range validation, units, citations, and refusal when evidence is insufficient.",
        "A gold evaluation set of Jerusalem questions, source records, expected extracts, financial cases, and known failure modes.",
        "Continuous evaluation for factual grounding, tool selection, calculation integrity, recommendation consistency, latency, cost, and policy compliance.",
        "Prompt/version registry and experiment tracking so agent behavior changes are reviewable and reversible.",
    ])
    page_break(doc)

    add_heading(doc, "6. Production Infrastructure", 1)
    add_para(doc, "V1 should be production-simple, but the boundaries must support large-scale data later. The following architecture grows from Render/PostgreSQL into a resilient data and ML platform without rewriting the agent contract.")
    add_table(doc, ["System", "V1 production requirement", "Scale path"], [
        ["API and runtime", "Containerized FastAPI service on Render, health checks, background operation worker, autoscaling-ready stateless instances.", "Kubernetes or managed container platform; separate API, workers, and capability services."],
        ["Transactional database", "Managed PostgreSQL, Alembic migrations, backups, PITR, tenant-aware access patterns.", "Read replicas, partitioning, PostGIS, RLS, warehouse replication."],
        ["Raw evidence", "Object storage for source payloads, documents, and derived artifacts; database retains references and hashes.", "Data lakehouse, lifecycle policies, immutable provenance archive."],
        ["Ingestion", "Connector workers submit idempotent batches; bounded retry and dead-letter queue.", "Message bus, stream processor, schema registry, backpressure, per-source quotas."],
        ["Analytics", "Operational metrics and audit logs; initial scheduled aggregates.", "Warehouse/lakehouse, geospatial engine, feature store, BI and semantic layer."],
        ["ML serving", "Versioned deterministic finance service plus provider-managed LLM calls.", "Model registry, feature store, offline/online parity, model serving, evaluation pipeline."],
        ["Security", "Secret references, encrypted provider credentials, TLS, operator authentication, audit logs.", "Enterprise SSO, RBAC/ABAC, KMS, tenant isolation, DLP, SIEM integration."],
        ["Observability", "Structured logs, request IDs, operation status, error tracking, uptime checks.", "OpenTelemetry traces, data lineage, model monitoring, cost attribution, SLOs."],
    ], [1900, 4250, 3210])
    add_heading(doc, "Scale architecture for millions of sources", 2)
    add_numbered(doc, [
        "Connector fleet fetches data under source-specific legal, rate, and credential controls.",
        "A durable queue buffers events and isolates source volatility from the decision API.",
        "Raw payloads are written once to object storage with content hashes and retention policy.",
        "Stream workers validate, resolve entities, normalize units, detect duplicates, and emit typed metric events.",
        "A feature/materialization job updates neighborhood context while retaining history and conflicts.",
        "The Maggical runtime queries compact, prepared context snapshots instead of scanning raw data during an agent interaction.",
    ])
    page_break(doc)

    add_heading(doc, "7. Governance, Security, and Trust", 1)
    add_table(doc, ["Risk", "Required control"], [
        ["Financial overreach", "Decision support only by default. Recommendations lead to due diligence or review, never autonomous capital execution."],
        ["Weak or stale data", "Freshness thresholds, confidence gates, corroboration rules, source visibility, and collect-more-evidence outcomes."],
        ["Prompt/model hallucination", "Grounded tool calls, structured schema validation, no direct database writes from LLM output, evaluation gates."],
        ["Tenant data exposure", "Organization isolation, least-privilege roles, audited access, encrypted secrets, scoped provider connections."],
        ["Model drift", "Backtesting, calibration metrics, model registry, approval process for model updates, and rollback."],
        ["Source licensing", "Source registry with license terms, permitted use, retention, attribution, and legal owner."],
    ], [2450, 6910])
    add_heading(doc, "Non-negotiable product rules", 2)
    add_bullets(doc, [
        "No recommendation without an evidence summary and disclosed uncertainty.",
        "No financial conclusion presented as personalized investment advice without appropriate legal/compliance design and customer agreement.",
        "No irreversible or high-impact action without policy evaluation and configured human approval.",
        "No hidden model change: every scenario, prompt, financial model, and feature set is versioned.",
        "No raw customer/provider secrets in application records, logs, prompts, or audit payloads.",
    ])
    page_break(doc)

    add_heading(doc, "8. Delivery Roadmap", 1)
    add_table(doc, ["Phase", "Outcome", "Exit criteria"], [
        ["0. Product proof", "Local backend and Infra Engine demonstrate a real city context and $30M scenario.", "Operator can query context, create scenario, inspect audit history, and reload persisted result."],
        ["1. Production foundation", "Render/PostgreSQL deployment; public backend connected to Lovable; security and operational baseline.", "Migrations, backups, health checks, CORS, secrets, logs, and end-to-end production smoke test pass."],
        ["2. Trusted Jerusalem data", "First approved connectors and measurable data-quality pipeline for 5-10 neighborhoods.", "Freshness, provenance, licensing, validation, and conflict handling visible in product."],
        ["3. Investment Analyst", "Deployable agent produces a governed, source-backed decision package.", "Human operator can approve a due-diligence next step; no model output bypasses governance."],
        ["4. Intelligence advantage", "Forecasting, retrieval, evaluation, and feedback loop calibrated from real outcomes.", "Measured gains over baseline analyst workflow and documented model calibration."],
        ["5. Platform expansion", "Additional cities, asset classes, enterprise integrations, and high-volume source infrastructure.", "Repeatable city-launch playbook and tenant-safe operations."],
    ], [1500, 4200, 3660])
    add_heading(doc, "Next 30 days", 2)
    add_numbered(doc, [
        "Commit the Jerusalem engine and frontend changes; establish separate backend/frontend release notes.",
        "Deploy backend to Render with managed PostgreSQL; run Alembic migrations and connect Infra Engine to the public API.",
        "Add a city overview endpoint so the frontend obtains neighborhood summary data in one request rather than a context call per row.",
        "Create a source registry and select the first legally usable authoritative/licensed Jerusalem data sources.",
        "Define the first customer decision template and validate every financial assumption with a real domain expert.",
        "Create the Jerusalem Investment Analyst agent configuration and approval policy.",
    ])
    add_heading(doc, "Key decisions needed now", 2)
    add_table(doc, ["Decision", "Why it matters"], [
        ["First customer and asset class", "Determines metrics, simulation assumptions, data licenses, and what success means."],
        ["Authoritative source partners", "Determines whether the engine can become trusted rather than merely informative."],
        ["Decision-rights policy", "Defines what an agent can recommend, what must be reviewed, and what it can never execute."],
        ["Cloud and data budget", "Sets the first reliable production architecture and the pace of connector/ML expansion."],
    ], [2850, 6510])
    add_callout(doc, "The breakthrough thesis", "Maggical wins by making agents operationally trustworthy: they reason over live, attributable world context; use transparent financial models; show uncertainty; learn from outcomes; and remain governed by the people and organizations they serve.", "EAF2F8")

    doc.save(OUT)


if __name__ == "__main__":
    build()
