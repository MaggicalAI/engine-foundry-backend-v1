import os
from pathlib import Path


def pytest_configure() -> None:
    test_db = Path(".maggical/test-runtime.db").resolve()
    test_db.parent.mkdir(parents=True, exist_ok=True)
    if test_db.exists():
        test_db.unlink()
    os.environ["MAGGICAL_DATABASE_URL"] = f"sqlite:///{test_db.as_posix()}"
    os.environ["MAGGICAL_AUTO_CREATE_TABLES"] = "true"
    os.environ["MAGGICAL_SEED_DEMO_DATA"] = "true"
    os.environ["MAGGICAL_OPERATION_WORKER_ENABLED"] = "false"
