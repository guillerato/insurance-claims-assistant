"""Shared test configuration.

Tests marked `integration` need a local service container, the embedding model or both, for example
`@pytest.mark.integration("qdrant", "model")`. The test is skipped when a service does not accept a
TCP connection or the model is not downloaded. Override a service's address with the environment
variable named in `INTEGRATION_SERVICES` (format `host:port`).

`INTEGRATION_REQUIRED` (such as `qdrant,model`) lists what must be there: the test then fails
instead of being skipped. CI sets it, so these tests cannot silently stop running. An unknown name
stops pytest at once.
"""

import os
import socket

import pytest

from claims_assistant.config import Settings
from claims_assistant.rag.download_model import DEFAULT_MODEL_PATH, MODEL_FILES

# service name -> (environment variable with "host:port", default address)
INTEGRATION_SERVICES: dict[str, tuple[str, str]] = {
    "postgres": ("INTEGRATION_POSTGRES_ADDRESS", "localhost:5432"),
    "qdrant": ("INTEGRATION_QDRANT_ADDRESS", "localhost:6333"),
}

MODEL = "model"

# LangGraph brings LangSmith, which sends every run to an outside service if one of these is "true".
_TRACING_VARIABLES = (
    "LANGSMITH_TRACING",
    "LANGSMITH_TRACING_V2",
    "LANGCHAIN_TRACING",
    "LANGCHAIN_TRACING_V2",
)

_PROBE_TIMEOUT_SECONDS = 0.5
_reachable: dict[str, bool] = {}


def service_address(service: str) -> str:
    env_var, default = INTEGRATION_SERVICES[service]
    return os.environ.get(env_var, default)


def _is_reachable(address: str) -> bool:
    if address not in _reachable:
        host, _, port = address.rpartition(":")
        try:
            with socket.create_connection((host, int(port)), timeout=_PROBE_TIMEOUT_SECONDS):
                _reachable[address] = True
        except OSError, ValueError:
            _reachable[address] = False
    return _reachable[address]


def parse_required(value: str) -> set[str]:
    """Read INTEGRATION_REQUIRED. A typo is an error: ignoring it would skip the tests again."""
    names = {name.strip() for name in value.split(",")} - {""}
    known = {*INTEGRATION_SERVICES, MODEL}
    if unknown := names - known:
        raise pytest.UsageError(
            f"INTEGRATION_REQUIRED has unknown names {sorted(unknown)}; "
            f"use {', '.join(sorted(known))}"
        )
    return names


def _required() -> set[str]:
    return parse_required(os.environ.get("INTEGRATION_REQUIRED", ""))


def pytest_configure() -> None:
    """Check the setting even when no integration test is selected."""
    _required()


def pytest_runtest_setup(item: pytest.Item) -> None:
    marker = item.get_closest_marker("integration")
    if marker is None:
        return
    known = {*INTEGRATION_SERVICES, MODEL}
    if not marker.args or not known.issuperset(marker.args):
        pytest.fail(
            f"integration marker needs one or more of {sorted(known)}, got {marker.args!r}",
            pytrace=False,
        )
    required = _required()
    problems = {need: problem for need in marker.args if (problem := _missing(need))}
    # Required ones first: skipping for an optional one would hide that a required one is missing.
    for need, problem in problems.items():
        if need in required:
            pytest.fail(f"{problem}, and INTEGRATION_REQUIRED lists it", pytrace=False)
    if problems:
        pytest.skip("; ".join(problems.values()))


def _missing(need: str) -> str | None:
    """Say what is wrong with a service or the model, or None if the test can use it."""
    if need == MODEL:
        if all((DEFAULT_MODEL_PATH / name).is_file() for name in MODEL_FILES):
            return None
        return f"embedding model not downloaded to {DEFAULT_MODEL_PATH}"
    address = service_address(need)
    return None if _is_reachable(address) else f"{need} not reachable at {address}"


@pytest.fixture(autouse=True)
def _isolated_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hide the developer's settings variables so every test starts from the defaults."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


@pytest.fixture(autouse=True)
def _no_tracing(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep the graph's runs on this machine, whatever the developer's environment says."""
    for name in _TRACING_VARIABLES:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def anyio_backend() -> str:
    """Run tests marked `anyio` on asyncio, the event loop the app uses."""
    return "asyncio"
