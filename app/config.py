"""Application configuration, loaded from environment variables / .env."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the URL shortener service."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # SQLAlchemy connection string for the PostgreSQL database.
    database_url: str = (
        "postgresql+psycopg://postgres:postgres@localhost:5432/url_shortener"
    )

    # Public base URL, used to build the short link returned to clients.
    base_url: str = "http://localhost:8000"

    # Number of characters in a generated short code.
    short_code_length: int = 7


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance so the .env file is read only once."""
    return Settings()
