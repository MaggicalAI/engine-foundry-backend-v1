from typing import TYPE_CHECKING

from maggical.domain.schemas import AuditEvent, Entity, WorldAssertion

if TYPE_CHECKING:
    from maggical.platform.store import RuntimeStore


class WorldStateService:
    def __init__(self, store: "RuntimeStore") -> None:
        self.store = store

    def list_entities(
        self, environment_id: str, entity_types: list[str] | None = None
    ) -> list[Entity]:
        self.store.get(self.store.environments, environment_id, "environment")
        return [
            entity
            for entity in self.store.entities.values()
            if entity.environment_id == environment_id
            and (not entity_types or entity.type in entity_types)
        ]

    def list_state(self, environment_id: str) -> list[WorldAssertion]:
        self.store.get(self.store.environments, environment_id, "environment")
        return [
            assertion
            for assertion in self.store.world_assertions.values()
            if assertion.environment_id == environment_id
        ]

    def list_changes(self, environment_id: str) -> list[AuditEvent]:
        self.store.get(self.store.environments, environment_id, "environment")
        return [
            event
            for event in self.store.audit_events.values()
            if event.environment_id == environment_id
            and event.event_type
            in {"observation.received", "world_state.changed", "entity.created", "action.verified"}
        ]
