from pathlib import Path

import pytest
from pydantic import ValidationError

from claims_assistant.config import Settings
from claims_assistant.rag.download_model import DEFAULT_MODEL_PATH

ENV_EXAMPLE = Path(__file__).resolve().parents[1] / ".env.example"


def test_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.app_name == "Insurance Claims Assistant"
    assert settings.log_level == "INFO"
    assert settings.rules_path == Path("rules/coverage.yaml")
    assert settings.policy_wording_path == Path("data/policy_wording/condiciones-generales-auto.md")
    assert str(settings.policy_api_url) == "http://localhost:8001/"
    assert settings.policy_api_timeout_seconds == 3
    assert str(settings.qdrant_url) == "http://localhost:6333/"
    assert settings.embedding_model_path == DEFAULT_MODEL_PATH
    assert (
        settings.database_url.get_secret_value()
        == "postgresql+psycopg://postgres:postgres@localhost:5432/claims"
    )
    assert settings.anthropic_api_key is None
    assert settings.classifier_model == "claude-haiku-5-5"
    assert settings.classifier_timeout_seconds == 30
    assert settings.justification_model == "claude-sonnet-5-6"
    assert settings.justification_timeout_seconds == 30


def test_reads_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_NAME", "Asistente de siniestros")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("RULES_PATH", "/etc/claims/rules.yaml")
    monkeypatch.setenv("POLICY_WORDING_PATH", "/etc/claims/wording.md")
    monkeypatch.setenv("POLICY_API_URL", "http://policy-api:8000")
    monkeypatch.setenv("POLICY_API_TIMEOUT_SECONDS", "1.5")
    monkeypatch.setenv("QDRANT_URL", "http://qdrant:6333")
    monkeypatch.setenv("EMBEDDING_MODEL_PATH", "/opt/model")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://app@db:5433/cases")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    monkeypatch.setenv("CLASSIFIER_MODEL", "claude-other")
    monkeypatch.setenv("CLASSIFIER_TIMEOUT_SECONDS", "12.5")
    monkeypatch.setenv("JUSTIFICATION_MODEL", "claude-another")
    monkeypatch.setenv("JUSTIFICATION_TIMEOUT_SECONDS", "20.5")

    settings = Settings(_env_file=None)

    assert settings.app_name == "Asistente de siniestros"
    assert settings.log_level == "DEBUG"
    assert settings.rules_path == Path("/etc/claims/rules.yaml")
    assert settings.policy_wording_path == Path("/etc/claims/wording.md")
    assert str(settings.policy_api_url) == "http://policy-api:8000/"
    assert settings.policy_api_timeout_seconds == 1.5
    assert str(settings.qdrant_url) == "http://qdrant:6333/"
    assert settings.embedding_model_path == Path("/opt/model")
    assert settings.database_url.get_secret_value() == "postgresql+psycopg://app@db:5433/cases"
    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == "sk-test"
    assert settings.classifier_model == "claude-other"
    assert settings.classifier_timeout_seconds == 12.5
    assert settings.justification_model == "claude-another"
    assert settings.justification_timeout_seconds == 20.5


@pytest.mark.parametrize("blank", ["", "  "])
def test_a_blank_api_key_is_no_key(monkeypatch: pytest.MonkeyPatch, blank: str) -> None:
    """An empty line in `.env` or in Dokploy must not look like a key."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", blank)

    assert Settings(_env_file=None).anthropic_api_key is None


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ANTHROPIC_API_KEY", "sk-test"),
        ("DATABASE_URL", "postgresql+psycopg://app:sk-test@db/claims"),
    ],
)
def test_a_secret_is_never_shown(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    monkeypatch.setenv(name, value)

    settings = Settings(_env_file=None)

    assert "sk-test" not in f"{settings!r} {settings} {settings.model_dump_json()}"


def test_rejects_invalid_log_level(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "LOUD")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("POLICY_API_URL", "policy-api:8000"),
        ("POLICY_API_TIMEOUT_SECONDS", "0"),
        ("POLICY_API_TIMEOUT_SECONDS", "inf"),
        ("POLICY_API_TIMEOUT_SECONDS", "nan"),
        ("CLASSIFIER_TIMEOUT_SECONDS", "0"),
        ("CLASSIFIER_TIMEOUT_SECONDS", "inf"),
        ("CLASSIFIER_MODEL", ""),
        ("JUSTIFICATION_TIMEOUT_SECONDS", "0"),
        ("JUSTIFICATION_TIMEOUT_SECONDS", "inf"),
        ("JUSTIFICATION_MODEL", ""),
    ],
)
def test_rejects_unusable_service_settings(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    monkeypatch.setenv(name, value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_env_example_documents_every_setting() -> None:
    lines = ENV_EXAMPLE.read_text(encoding="utf-8").splitlines()
    keys = {
        line.split("=", 1)[0].strip()
        for line in lines
        if line.strip() and not line.lstrip().startswith("#")
    }

    assert keys == {name.upper() for name in Settings.model_fields}


def test_env_example_values_are_valid() -> None:
    settings = Settings(_env_file=ENV_EXAMPLE)

    assert settings == Settings(_env_file=None)
