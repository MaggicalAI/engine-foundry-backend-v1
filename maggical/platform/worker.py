import asyncio
from contextlib import suppress
from dataclasses import dataclass

from maggical.platform.store import RuntimeStore


@dataclass
class WorkerStats:
    running: bool = False
    ticks: int = 0
    processed: int = 0
    last_operation_id: str | None = None
    last_error: str | None = None


class OperationWorker:
    def __init__(self, store: RuntimeStore, interval_seconds: float) -> None:
        self.store = store
        self.interval_seconds = interval_seconds
        self.stats = WorkerStats()
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self.stats.running = True
        self._task = asyncio.create_task(self._run(), name="maggical-operation-worker")

    async def stop(self) -> None:
        self.stats.running = False
        if self._task is None:
            return
        self._task.cancel()
        with suppress(asyncio.CancelledError):
            await self._task
        self._task = None

    def tick(self):
        self.stats.ticks += 1
        try:
            operation = self.store.operation_service.run_next()
        except Exception as exc:
            self.stats.last_error = str(exc)
            raise
        if operation is not None:
            self.stats.processed += 1
            self.stats.last_operation_id = operation.id
            self.stats.last_error = None
        return operation

    async def _run(self) -> None:
        while self.stats.running:
            try:
                self.tick()
            except Exception:
                # Keep the worker alive; the error is captured in stats for inspection.
                pass
            await asyncio.sleep(self.interval_seconds)
