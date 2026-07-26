from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from maggical.api.v1.router import router as v1_router
from maggical.platform.config import get_settings
from maggical.platform.dependencies import get_store
from maggical.platform.worker import OperationWorker


CONSOLE_DIR = Path(__file__).parent / "console"


def create_app() -> FastAPI:
    settings = get_settings()
    store = get_store()
    if settings.seed_demo_data:
        store.seed()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        worker: OperationWorker | None = None
        if settings.operation_worker_enabled:
            worker = OperationWorker(store, settings.operation_worker_interval_seconds)
            worker.start()
        app.state.operation_worker = worker
        try:
            yield
        finally:
            if worker is not None:
                await worker.stop()

    app = FastAPI(
        title="Maggical Runtime API",
        version="0.1.0",
        description="A physical-world agent runtime control plane.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "https://infra-engine.lovable.app",
            "http://localhost:3000",
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(v1_router, prefix="/v1")

    if CONSOLE_DIR.exists():
        app.mount(
            "/console/assets",
            StaticFiles(directory=CONSOLE_DIR),
            name="console_assets",
        )

        @app.get("/console", include_in_schema=False)
        def operator_console() -> FileResponse:
            return FileResponse(CONSOLE_DIR / "index.html")

    @app.get("/")
    def root() -> dict[str, str]:
        return {"service": "maggical-runtime", "status": "running", "version": "0.1.0"}

    return app


app = create_app()
