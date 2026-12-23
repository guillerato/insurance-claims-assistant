"""Application settings, read only from environment variables (and an optional `.env`)."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class Settings(BaseSettings):
    """Runtime configuration. Every field maps to the upper-case environment variable."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Insurance Claims Assistant"
    log_level: LogLevel = "INFO"

    # Relative to the working directory: the repo root locally, /app in the image.
    rules_path: Path = Path("rules/coverage.yaml")
    policy_wording_path: Path = Path("data/policy_wording/condiciones-generales-auto.md")


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once."""
    return Settings()
