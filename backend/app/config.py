from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from environment variables (see .env.example)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://flags:flags@localhost:5432/flags"
    redis_url: str = "redis://localhost:6379/0"
    db_pool_size: int = 5
    cache_ttl_seconds: int = 60
    outbox_relay_enabled: bool = True
    outbox_relay_interval_seconds: float = 2.0
    log_level: str = "INFO"
    seed_sample_data: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
