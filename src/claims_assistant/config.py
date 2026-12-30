"""Application settings, read only from environment variables (and an optional `.env`)."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, HttpUrl, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


def _blank_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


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

    # Secret because it can carry the password. In Docker the password goes apart, in PGPASSWORD.
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://postgres:postgres@localhost:5432/claims"
    )

    # Without a key the app starts, but no LLM answers: every claim goes to review.
    anthropic_api_key: Annotated[SecretStr | None, BeforeValidator(_blank_to_none)] = None
    classifier_model: Annotated[str, Field(min_length=1)] = "claude-haiku-5-5"
    # Limit for reading one description, with every retry and wait. Each attempt gets half of it.
    classifier_timeout_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 30.0
    justification_model: Annotated[str, Field(min_length=1)] = "claude-sonnet-5-6"
    # Limit for writing one justification, with every retry and wait. Each attempt gets half of it.
    justification_timeout_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 30.0


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings, read once."""
    return Settings()
