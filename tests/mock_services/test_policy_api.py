"""The simulated policy API: serves the sample policies and fails only when told to."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mock_services.policy_api.app import (
    ERROR_POLICY_ID,
    SLOW_POLICY_ID,
    SLOW_SECONDS,
    TIMEOUT_POLICY_ID,
    TIMEOUT_SECONDS,
    PolicyApiSettings,
    create_app,
)

POLICIES_DIR = Path(__file__).resolve().parents[2] / "data" / "policies"
POLICY_FILES = sorted(POLICIES_DIR.glob("*.json"))


class RecordedSleep:
    """Stands in for `asyncio.sleep`: records the delay and returns at once."""

    def __init__(self) -> None:
        self.delays: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.delays.append(seconds)


@pytest.fixture
def sleep() -> RecordedSleep:
    return RecordedSleep()


def client(sleep: RecordedSleep, *, failure_mode: bool) -> TestClient:
    settings = PolicyApiSettings(failure_mode=failure_mode, policies_dir=POLICIES_DIR)
    return TestClient(create_app(settings, sleep=sleep))


def test_sample_policies_exist() -> None:
    """Without this, the parametrized test below would pass on an empty folder."""
    assert POLICY_FILES


@pytest.mark.parametrize("path", POLICY_FILES, ids=lambda path: path.stem)
def test_serves_every_sample_policy_unchanged(path: Path, sleep: RecordedSleep) -> None:
    response = client(sleep, failure_mode=False).get(f"/policies/{path.stem}")

    assert response.status_code == 200
    assert response.json() == json.loads(path.read_text(encoding="utf-8"))
    assert sleep.delays == []


@pytest.mark.parametrize("failure_mode", [False, True])
def test_unknown_policy_is_404(sleep: RecordedSleep, failure_mode: bool) -> None:
    response = client(sleep, failure_mode=failure_mode).get("/policies/POL-0000")

    assert response.status_code == 404


def test_health(sleep: RecordedSleep) -> None:
    response = client(sleep, failure_mode=False).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_failure_mode_is_off_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("POLICY_API_FAILURE_MODE", raising=False)

    assert PolicyApiSettings().failure_mode is False


def test_failure_mode_is_enabled_by_its_environment_variable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("POLICY_API_FAILURE_MODE", "true")

    assert PolicyApiSettings().failure_mode is True


def test_error_id_always_answers_500(sleep: RecordedSleep) -> None:
    api = client(sleep, failure_mode=True)

    statuses = [api.get(f"/policies/{ERROR_POLICY_ID}").status_code for _ in range(3)]

    assert statuses == [500, 500, 500]
    assert sleep.delays == []


def test_timeout_id_waits_and_never_returns_a_policy(sleep: RecordedSleep) -> None:
    response = client(sleep, failure_mode=True).get(f"/policies/{TIMEOUT_POLICY_ID}")

    assert response.status_code == 504
    assert sleep.delays == [TIMEOUT_SECONDS]


def test_slow_id_waits_and_then_returns_the_policy(sleep: RecordedSleep) -> None:
    response = client(sleep, failure_mode=True).get(f"/policies/{SLOW_POLICY_ID}")

    assert response.status_code == 200
    assert response.json()["policy_id"] == SLOW_POLICY_ID
    assert sleep.delays == [SLOW_SECONDS]


def test_failure_mode_leaves_other_policies_alone(sleep: RecordedSleep) -> None:
    response = client(sleep, failure_mode=True).get("/policies/POL-1002")

    assert response.status_code == 200
    assert sleep.delays == []


@pytest.mark.parametrize(
    ("policy_id", "status"),
    [(ERROR_POLICY_ID, 404), (TIMEOUT_POLICY_ID, 404), (SLOW_POLICY_ID, 200)],
)
def test_reserved_ids_do_nothing_special_when_failure_mode_is_off(
    sleep: RecordedSleep, policy_id: str, status: int
) -> None:
    response = client(sleep, failure_mode=False).get(f"/policies/{policy_id}")

    assert response.status_code == status
    assert sleep.delays == []


@pytest.mark.parametrize("folder", ["empty", "missing"])
def test_does_not_start_without_policies(tmp_path: Path, folder: str) -> None:
    (tmp_path / "empty").mkdir()

    with pytest.raises(RuntimeError, match=r"no policies found in .*" + folder):
        create_app(PolicyApiSettings(policies_dir=tmp_path / folder))
