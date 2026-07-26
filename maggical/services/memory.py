from typing import TYPE_CHECKING

from maggical.domain.schemas import Memory, MemoryCreate

if TYPE_CHECKING:
    from maggical.platform.store import RuntimeStore


class MemoryService:
    def __init__(self, store: "RuntimeStore") -> None:
        self.store = store

    def create(self, data: MemoryCreate) -> Memory:
        agent = self.store.get(self.store.agents, data.agent_id, "agent")
        memory = Memory(id=self.store.ids.next("mem"), **data.model_dump())
        self.store.memories[memory.id] = memory
        self.store.record_audit(
            organization_id=agent.organization_id,
            environment_id=agent.environment_id,
            actor_id=agent.id,
            event_type="memory.created",
            subject_type="memory",
            subject_id=memory.id,
            payload=memory.model_dump(mode="json"),
        )
        return memory
