from datetime import UTC, datetime
from typing import TYPE_CHECKING

from maggical.domain.enums import FactStatus
from maggical.domain.schemas import Observation, ObservationCreate, WorldAssertion

if TYPE_CHECKING:
    from maggical.platform.store import RuntimeStore


class ObservationService:
    def __init__(self, store: "RuntimeStore") -> None:
        self.store = store

    def ingest(self, data: ObservationCreate) -> Observation:
        source = self.store.get(self.store.sources, data.source_id, "source")
        if data.entity_id is not None:
            self.store.get(self.store.entities, data.entity_id, "entity")
        source.last_seen_at = datetime.now(UTC)
        self.store.sources[source.id] = source

        observation = Observation(
            id=self.store.ids.next("obs"),
            environment_id=source.environment_id,
            **data.model_dump(),
        )
        self.store.observations[observation.id] = observation

        assertion = WorldAssertion(
            id=self.store.ids.next("wst"),
            environment_id=source.environment_id,
            entity_id=observation.entity_id,
            predicate=observation.type,
            value=observation.payload,
            status=FactStatus.CONFIRMED if observation.confidence >= 0.7 else FactStatus.UNKNOWN,
            confidence=observation.confidence,
            valid_from=observation.observed_at,
            observation_ids=[observation.id],
        )
        self.store.world_assertions[assertion.id] = assertion

        self.store.record_audit(
            organization_id=self.store.environments[source.environment_id].organization_id,
            environment_id=source.environment_id,
            event_type="observation.received",
            subject_type="observation",
            subject_id=observation.id,
            payload={"world_assertion_id": assertion.id, "type": observation.type},
        )
        return observation
