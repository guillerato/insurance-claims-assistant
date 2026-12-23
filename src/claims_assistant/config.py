"""Application settings, read only from environment variables (and an optional `.env`)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, HttpUrl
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

    policy_api_url: HttpUrl = HttpUrl("http://localhost:8001")
    # Limit for each whole attempt. There are up to three, so it also bounds how long a claim waits.
    policy_api_timeout_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 3.0

    qdrant_url: HttpUrl = HttpUrl("http://localhost:6333")
    # Folder written by `python -m claims_assistant.rag.download_model`.
    embedding_model_path: Path = Path(".models/jina-embeddings-v2-base-es")


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once."""
    return Settings()
