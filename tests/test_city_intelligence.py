from fastapi.testclient import TestClient

from maggical.app import create_app


def test_city_ingestion_creates_agent_usable_context_and_reproducible_scenario() -> None:
    client = TestClient(create_app())
    neighborhoods = client.get("/v1/city/environments/env_master_jlm/neighborhoods")
    assert neighborhoods.status_code == 200
    katamon = next(item for item in neighborhoods.json() if item["code"] == "JLM_KATAMON")

    ingestion_payload = {
        "source_id": "src_municipality",
        "idempotency_key": "katamon-market-update-2026-07-26",
        "records": [
            {
                "neighborhood_id": katamon["id"],
                "metric": "market.annual_growth_rate",
                "value": 0.05,
                "unit": "ratio",
                "confidence": 0.92,
                "evidence_uri": "https://example.invalid/katamon-market-update",
            },
            {
                "neighborhood_id": katamon["id"],
                "metric": "market.vacancy_rate",
                "value": 0.04,
                "unit": "ratio",
                "confidence": 0.88,
            },
        ],
    }
    first_ingestion = client.post("/v1/city/ingestion", json=ingestion_payload)
    duplicate_ingestion = client.post("/v1/city/ingestion", json=ingestion_payload)
    assert first_ingestion.status_code == 200
    assert duplicate_ingestion.status_code == 200
    assert first_ingestion.json()["id"] == duplicate_ingestion.json()["id"]

    context = client.get(f"/v1/city/neighborhoods/{katamon['id']}/context")
    assert context.status_code == 200
    metrics = {item["metric"]: item for item in context.json()["metrics"]}
    assert metrics["market.annual_growth_rate"]["value"] == 0.05
    assert context.json()["source_count"] == 1

    scenario = client.post(
        "/v1/city/scenarios",
        json={
            "name": "Katamon $30M residential investment",
            "neighborhood_id": katamon["id"],
            "requested_by": "usr_ops",
            "assumptions": {
                "initial_investment": 30_000_000,
                "holding_period_years": 5,
                "annual_gross_revenue": 6_000_000,
                "occupancy_rate": 0.9,
                "annual_operating_cost": 1_200_000,
                "annual_revenue_growth": 0.02,
                "annual_cost_growth": 0.03,
                "discount_rate": 0.1,
                "exit_value": 32_000_000,
            },
        },
    )
    assert scenario.status_code == 200
    scenario_payload = scenario.json()
    assert scenario_payload["model_version"] == "jerusalem-investment.v1"
    assert {case["name"] for case in scenario_payload["cases"]} == {"base", "upside", "downside"}
    assert scenario_payload["city_context_snapshot"]["metrics"]
    assert scenario_payload["cases"][0]["cash_flows"][0] == -30_000_000

    agent_action = client.post(
        "/v1/actions/propose",
        json={
            "agent_id": "agt_infra_jlm",
            "goal_id": "goal_delivery_continuity",
            "capability": "city.context.query",
            "input": {"neighborhood_id": katamon["id"]},
            "expected_outcome": {"type": "city_context_returned"},
            "idempotency_key": "agent-katamon-city-context",
        },
    )
    assert agent_action.status_code == 200
    operation = client.post(f"/v1/operations/{agent_action.json()['operation_id']}/run")
    assert operation.status_code == 200
    assert operation.json()["status"] == "succeeded"
