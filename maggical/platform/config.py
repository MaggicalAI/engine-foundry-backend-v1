from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MAGGICAL_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./.maggical/runtime.db"
    auto_create_tables: bool = True
    seed_demo_data: bool = True
    operation_worker_enabled: bool = True
    operation_worker_interval_seconds: float = 1.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
