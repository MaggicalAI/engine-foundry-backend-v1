from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from maggical.domain.schemas import (
    CityIngestionBatch,
    CityIngestionRequest,
    CityMetricSnapshot,
    CityNeighborhood,
    CityNeighborhoodCreate,
    FinancialAssumptions,
    InvestmentScenario,
    InvestmentScenarioCreate,
    NeighborhoodContext,
    ObservationCreate,
    ScenarioShock,
    SimulationCase,
)

if TYPE_CHECKING:
    from maggical.platform.store import RuntimeStore


MODEL_VERSION = "jerusalem-investment.v1"


class CityIntelligenceService:
    """Evidence-backed city context and deterministic investment simulation."""

    def __init__(self, store: "RuntimeStore") -> None:
        self.store = store

    def create_neighborhood(self, data: CityNeighborhoodCreate) -> CityNeighborhood:
        self.store.get(self.store.environments, data.environment_id, "environment")
        if any(
            neighborhood.environment_id == data.environment_id and neighborhood.code == data.code
            for neighborhood in self.store.city_neighborhoods.values()
        ):
            raise self.store.conflict_error("neighborhood code already exists in this environment")
        neighborhood = CityNeighborhood(id=self.store.ids.next("nbr"), **data.model_dump())
        self.store.city_neighborhoods[neighborhood.id] = neighborhood
        environment = self.store.environments[neighborhood.environment_id]
        self.store.record_audit(
            organization_id=environment.organization_id,
            environment_id=environment.id,
            event_type="city.neighborhood.created",
            subject_type="city_neighborhood",
            subject_id=neighborhood.id,
            payload=neighborhood.model_dump(mode="json"),
        )
        return neighborhood

    def list_neighborhoods(self, environment_id: str) -> list[CityNeighborhood]:
        self.store.get(self.store.environments, environment_id, "environment")
        return sorted(
            (
                neighborhood
                for neighborhood in self.store.city_neighborhoods.values()
                if neighborhood.environment_id == environment_id
            ),
            key=lambda item: item.canonical_name,
        )

    def ingest(self, data: CityIngestionRequest) -> CityIngestionBatch:
        source = self.store.get(self.store.sources, data.source_id, "source")
        duplicate = next(
            (
                batch
                for batch in self.store.city_ingestion_batches.values()
                if batch.source_id == data.source_id and batch.idempotency_key == data.idempotency_key
            ),
            None,
        )
        if duplicate:
            return duplicate

        observation_ids: list[str] = []
        snapshot_ids: list[str] = []
        for record in data.records:
            neighborhood = self.store.get(
                self.store.city_neighborhoods, record.neighborhood_id, "city neighborhood"
            )
            if neighborhood.environment_id != source.environment_id:
                raise self.store.conflict_error("metric neighborhood must belong to source environment")
            observation = self.store.create_observation(
                ObservationCreate(
                    source_id=source.id,
                    entity_id=None,
                    observed_at=record.observed_at,
                    type=f"city.metric.{record.metric}",
                    payload={
                        "neighborhood_id": neighborhood.id,
                        "metric": record.metric,
                        "value": record.value,
                        "unit": record.unit,
                        "dimensions": record.dimensions,
                    },
                    confidence=record.confidence,
                    evidence_uri=record.evidence_uri,
                    schema_version=data.schema_version,
                )
            )
            snapshot = CityMetricSnapshot(
                id=self.store.ids.next("met"),
                environment_id=source.environment_id,
                neighborhood_id=neighborhood.id,
                source_id=source.id,
                observation_id=observation.id,
                metric=record.metric,
                value=record.value,
                unit=record.unit,
                observed_at=record.observed_at,
                confidence=record.confidence,
                evidence_uri=record.evidence_uri,
                dimensions=record.dimensions,
            )
            self.store.city_metric_snapshots[snapshot.id] = snapshot
            observation_ids.append(observation.id)
            snapshot_ids.append(snapshot.id)

        batch = CityIngestionBatch(
            id=self.store.ids.next("ing"),
            environment_id=source.environment_id,
            source_id=source.id,
            idempotency_key=data.idempotency_key,
            schema_version=data.schema_version,
            records_received=len(data.records),
            observation_ids=observation_ids,
            metric_snapshot_ids=snapshot_ids,
        )
        self.store.city_ingestion_batches[batch.id] = batch
        environment = self.store.environments[source.environment_id]
        self.store.record_audit(
            organization_id=environment.organization_id,
            environment_id=environment.id,
            event_type="city.ingestion.completed",
            subject_type="city_ingestion_batch",
            subject_id=batch.id,
            payload={"source_id": source.id, "records_received": batch.records_received},
        )
        return batch

    def neighborhood_context(self, neighborhood_id: str) -> NeighborhoodContext:
        neighborhood = self.store.get(self.store.city_neighborhoods, neighborhood_id, "city neighborhood")
        latest_by_metric: dict[str, CityMetricSnapshot] = {}
        for snapshot in self.store.city_metric_snapshots.values():
            if snapshot.neighborhood_id != neighborhood.id:
                continue
            current = latest_by_metric.get(snapshot.metric)
            if current is None or snapshot.observed_at > current.observed_at:
                latest_by_metric[snapshot.metric] = snapshot
        metrics = sorted(latest_by_metric.values(), key=lambda item: item.metric)
        now = datetime.now(UTC)
        freshness_scores = [self._freshness_score(item.observed_at, now) for item in metrics]
        source_count = len({item.source_id for item in metrics})
        return NeighborhoodContext(
            neighborhood=neighborhood,
            metrics=metrics,
            source_count=source_count,
            average_confidence=sum(item.confidence for item in metrics) / len(metrics) if metrics else 0,
            freshness_score=sum(freshness_scores) / len(freshness_scores) if freshness_scores else 0,
        )

    def create_scenario(self, data: InvestmentScenarioCreate) -> InvestmentScenario:
        neighborhood = self.store.get(self.store.city_neighborhoods, data.neighborhood_id, "city neighborhood")
        environment = self.store.get(self.store.environments, neighborhood.environment_id, "environment")
        context = self.neighborhood_context(neighborhood.id)
        market_adjustment = self._market_growth_adjustment(context) if data.use_city_market_adjustment else 0
        shocks = data.shocks or self._default_shocks()
        cases = [
            self._simulate_case(data.assumptions, shock, market_adjustment)
            for shock in shocks
        ]
        base = next((item for item in cases if item.name == "base"), cases[0])
        downside = next((item for item in cases if item.name == "downside"), base)
        recommendation, reasons = self._recommend(base, downside, context)
        scenario = InvestmentScenario(
            id=self.store.ids.next("scn"),
            organization_id=environment.organization_id,
            environment_id=environment.id,
            model_version=MODEL_VERSION,
            city_context_snapshot={
                "neighborhood_id": neighborhood.id,
                "metrics": [metric.model_dump(mode="json") for metric in context.metrics],
                "source_count": context.source_count,
                "average_confidence": context.average_confidence,
                "freshness_score": context.freshness_score,
                "market_growth_adjustment": market_adjustment,
                "captured_at": datetime.now(UTC),
            },
            cases=cases,
            recommendation=recommendation,
            recommendation_reasons=reasons,
            confidence=min(context.average_confidence, context.freshness_score),
            **data.model_dump(),
        )
        self.store.investment_scenarios[scenario.id] = scenario
        self.store.record_audit(
            organization_id=environment.organization_id,
            environment_id=environment.id,
            actor_id=data.requested_by,
            event_type="city.scenario.simulated",
            subject_type="investment_scenario",
            subject_id=scenario.id,
            payload={
                "neighborhood_id": neighborhood.id,
                "model_version": MODEL_VERSION,
                "recommendation": recommendation,
                "confidence": scenario.confidence,
            },
        )
        return scenario

    def list_scenarios(self, environment_id: str, neighborhood_id: str | None = None) -> list[InvestmentScenario]:
        scenarios = [
            scenario
            for scenario in self.store.investment_scenarios.values()
            if scenario.environment_id == environment_id
            and (neighborhood_id is None or scenario.neighborhood_id == neighborhood_id)
        ]
        return sorted(scenarios, key=lambda item: item.created_at, reverse=True)

    @staticmethod
    def _freshness_score(observed_at: datetime, now: datetime) -> float:
        age_days = max(0, (now - observed_at).total_seconds() / 86_400)
        return max(0, 1 - age_days / 180)

    @staticmethod
    def _market_growth_adjustment(context: NeighborhoodContext) -> float:
        for metric in context.metrics:
            if metric.metric == "market.annual_growth_rate" and metric.unit == "ratio":
                return max(-0.2, min(0.2, metric.value))
        return 0

    @staticmethod
    def _default_shocks() -> list[ScenarioShock]:
        return [
            ScenarioShock(name="base"),
            ScenarioShock(
                name="upside",
                revenue_multiplier=1.12,
                cost_multiplier=0.95,
                exit_value_multiplier=1.1,
                annual_growth_delta=0.02,
            ),
            ScenarioShock(
                name="downside",
                revenue_multiplier=0.82,
                cost_multiplier=1.15,
                exit_value_multiplier=0.8,
                annual_growth_delta=-0.03,
            ),
        ]

    def _simulate_case(
        self,
        assumptions: FinancialAssumptions,
        shock: ScenarioShock,
        market_adjustment: float,
    ) -> SimulationCase:
        cash_flows = [-assumptions.initial_investment]
        revenue_growth = assumptions.annual_revenue_growth + market_adjustment + shock.annual_growth_delta
        for year in range(1, assumptions.holding_period_years + 1):
            revenue = (
                assumptions.annual_gross_revenue
                * assumptions.occupancy_rate
                * shock.revenue_multiplier
                * (1 + revenue_growth) ** (year - 1)
            )
            costs = (
                assumptions.annual_operating_cost
                * shock.cost_multiplier
                * (1 + assumptions.annual_cost_growth) ** (year - 1)
            )
            cash_flow = revenue - costs
            if year == assumptions.holding_period_years:
                cash_flow += assumptions.exit_value * shock.exit_value_multiplier
            cash_flows.append(cash_flow)
        npv = sum(cash_flow / (1 + assumptions.discount_rate) ** year for year, cash_flow in enumerate(cash_flows))
        return SimulationCase(
            name=shock.name,
            cash_flows=[round(value, 2) for value in cash_flows],
            net_present_value=round(npv, 2),
            internal_rate_of_return=self._irr(cash_flows),
            total_return=round(sum(cash_flows), 2),
        )

    @staticmethod
    def _irr(cash_flows: list[float]) -> float | None:
        if not any(value < 0 for value in cash_flows) or not any(value > 0 for value in cash_flows):
            return None
        low, high = -0.99, 10.0
        for _ in range(120):
            rate = (low + high) / 2
            value = sum(cash_flow / (1 + rate) ** year for year, cash_flow in enumerate(cash_flows))
            if abs(value) < 0.01:
                return round(rate, 6)
            if value > 0:
                low = rate
            else:
                high = rate
        return round((low + high) / 2, 6)

    @staticmethod
    def _recommend(
        base: SimulationCase, downside: SimulationCase, context: NeighborhoodContext
    ) -> tuple[str, list[str]]:
        reasons = [
            f"Base-case NPV is {base.net_present_value:.2f}.",
            f"Downside-case NPV is {downside.net_present_value:.2f}.",
            f"City context uses {context.source_count} active source(s) with {context.freshness_score:.2f} freshness.",
        ]
        if context.source_count == 0 or context.freshness_score < 0.5:
            return "collect_more_evidence", reasons + ["City context is insufficiently fresh or sourced."]
        if base.net_present_value > 0 and downside.net_present_value >= 0:
            return "advance_to_due_diligence", reasons
        if base.net_present_value > 0:
            return "hold_for_risk_review", reasons + ["The downside case destroys value."]
        return "do_not_advance", reasons + ["The base case does not meet the model's value threshold."]
