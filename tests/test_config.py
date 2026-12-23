from pathlib import Path

import pytest
from pydantic import ValidationError

from claims_assistant.config import Settings

ENV_EXAMPLE = Path(__file__).resolve().parents[1] / ".env.example"


def test_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.app_name == "Insurance Claims Assistant"
    assert settings.log_level == "INFO"
    assert settings.rules_path == Path("rules/coverage.yaml")
    assert settings.policy_wording_path == Path("data/policy_wording/condiciones-generales-auto.md")


def test_reads_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_NAME", "Asistente de siniestros")
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("RULES_PATH", "/etc/claims/rules.yaml")
    monkeypatch.setenv("POLICY_WORDING_PATH", "/etc/claims/wording.md")

    settings = Settings(_env_file=None)

    assert settings.app_name == "Asistente de siniestros"
    assert settings.log_level == "DEBUG"
    assert settings.rules_path == Path("/etc/claims/rules.yaml")
    assert settings.policy_wording_path == Path("/etc/claims/wording.md")


def test_rejects_invalid_log_level(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOG_LEVEL", "LOUD")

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
