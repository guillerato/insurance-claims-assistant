"""Shared test configuration.

Tests marked `integration` need a local service container. Use
`@pytest.mark.integration("postgres")` or `@pytest.mark.integration("qdrant")`; the test is
skipped when the service does not accept a TCP connection. Override the address with the
environment variable named in `INTEGRATION_SERVICES` (format `host:port`).
"""

import os
import socket

import pytest

from claims_assistant.config import Settings

# service name -> (environment variable with "host:port", default address)
INTEGRATION_SERVICES: dict[str, tuple[str, str]] = {
    "postgres": ("INTEGRATION_POSTGRES_ADDRESS", "localhost:5432"),
    "qdrant": ("INTEGRATION_QDRANT_ADDRESS", "localhost:6333"),
}

_PROBE_TIMEOUT_SECONDS = 0.5
_reachable: dict[str, bool] = {}


def _service_address(service: str) -> str:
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


def pytest_runtest_setup(item: pytest.Item) -> None:
    marker = item.get_closest_marker("integration")
    if marker is None:
        return
    service = marker.args[0] if marker.args else marker.kwargs.get("service")
    if service not in INTEGRATION_SERVICES:
        known = ", ".join(sorted(INTEGRATION_SERVICES))
        pytest.fail(
            f"integration marker needs a known service ({known}), got {service!r}",
            pytrace=False,
        )
    address = _service_address(service)
    if not _is_reachable(address):
        pytest.skip(f"{service} not reachable at {address}")


@pytest.fixture(autouse=True)
def _isolated_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hide the developer's settings variables so every test starts from the defaults."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


@pytest.fixture
def anyio_backend() -> str:
    """Run tests marked `anyio` on asyncio, the event loop the app uses."""
    return "asyncio"
