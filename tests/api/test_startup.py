"""The app does not start unless the coverage rules are valid and match the policy wording."""

from pathlib import Path

import pytest

from claims_assistant.api.app import create_app
from claims_assistant.api.startup import StartupError
from claims_assistant.config import Settings

DEFAULTS = Settings(_env_file=None)


def write(path: Path, text: str) -> Path:
    path.write_text(text, encoding="utf-8")
    return path


def test_app_starts_with_the_shipped_files_and_keeps_them() -> None:
    app = create_app(DEFAULTS)

    assert len(app.state.coverage_rules.rules) == 13
    assert "2.5.2" in {clause.clause_id for clause in app.state.policy_wording}


@pytest.mark.parametrize("setting", ["rules_path", "policy_wording_path"])
def test_app_does_not_start_without_a_file(tmp_path: Path, setting: str) -> None:
    missing = tmp_path / "missing"

    with pytest.raises(StartupError, match=rf"cannot load .*{missing}"):
        create_app(DEFAULTS.model_copy(update={setting: missing}))


@pytest.mark.parametrize(
    ("text", "cause"),
    [
        ("rules: [", "invalid YAML"),
        ("rules: []", "at least 1 item"),
        ("rules: !!bool maybe", "invalid YAML"),
        ("rules: !!timestamp x", "invalid YAML"),
    ],
    ids=["malformed", "no-rules", "bad-bool-tag", "bad-timestamp-tag"],
)
def test_app_does_not_start_with_invalid_rules(tmp_path: Path, text: str, cause: str) -> None:
    path = write(tmp_path / "coverage.yaml", text)

    with pytest.raises(StartupError, match=rf"(?s)cannot load .*{path}.*{cause}"):
        create_app(DEFAULTS.model_copy(update={"rules_path": path}))


def test_app_does_not_start_with_an_invalid_wording(tmp_path: Path) -> None:
    path = write(tmp_path / "wording.md", "Sin cláusulas.")

    with pytest.raises(StartupError, match=rf"cannot load .*{path}.*has no clauses"):
        create_app(DEFAULTS.model_copy(update={"policy_wording_path": path}))


def test_app_does_not_start_if_a_file_is_not_utf8(tmp_path: Path) -> None:
    path = tmp_path / "wording.md"
    path.write_bytes("### 1.1.1 Cláusula".encode("latin-1"))

    with pytest.raises(StartupError, match=rf"cannot load .*{path}"):
        create_app(DEFAULTS.model_copy(update={"policy_wording_path": path}))


def test_app_does_not_start_if_a_rule_cites_an_unknown_clause(tmp_path: Path) -> None:
    shipped = DEFAULTS.rules_path.read_text(encoding="utf-8")
    path = write(tmp_path / "coverage.yaml", shipped.replace('"3.1.1"', '"99.9.9"'))

    with pytest.raises(StartupError, match=r"99\.9\.9 \(rule collision-comprehensive\)") as error:
        create_app(DEFAULTS.model_copy(update={"rules_path": path}))

    assert str(path) in str(error.value)
