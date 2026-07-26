from functools import lru_cache

from maggical.platform.database import initialize_database
from maggical.platform.store import RuntimeStore


@lru_cache
def get_store() -> RuntimeStore:
    initialize_database()
    return RuntimeStore()
