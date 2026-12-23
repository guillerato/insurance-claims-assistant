"""The client against the simulated policy API, in process: no socket and no real delay."""

from pathlib import Path

import httpx
import pytest

from claims_assistant.adapters.policy_client import (
    PolicyClient,
    PolicyNotFound,
    PolicyServiceUnavailable,
)
from claims_assistant.config import Settings
from mock_services.policy_api.app import (
    ERROR_POLICY_ID,
    SLOW_SECONDS,
    TIMEOUT_SECONDS,
    PolicyApiSettings,
    create_app,
)

pytestmark = pytest.mark.anyio

POLICIES_DIR = Path(__file__).resolve().parents[2] / "data" / "policies"
POLICY_IDS = sorted(path.stem for path in POLICIES_DIR.glob("*.json"))


async def no_wait(seconds: float) -> None:
    """Replace every delay, in the service and in the client."""


async def get_policy(policy_id: str) -> object:
    api = create_app(PolicyApiSettings(failure_mode=True, policies_dir=POLICIES_DIR), sleep=no_wait)
    transport = httpx.ASGITransport(app=api)
    async with httpx.AsyncClient(transport=transport, base_url="http://policy-api") as http:
        policy = await PolicyClient(http, sleep=no_wait).get_policy(policy_id)
        return policy.policy_id


@pytest.mark.parametrize("policy_id", POLICY_IDS)
async def test_reads_every_sample_policy(policy_id: str) -> None:
    assert await get_policy(policy_id) == policy_id


@pytest.mark.parametrize("policy_id", ["POL-0000", "POL-1002/", "./", "../"])
async def test_unknown_policy_is_not_found(policy_id: str) -> None:
    with pytest.raises(PolicyNotFound):
        await get_policy(policy_id)


async def test_the_reserved_error_id_ends_in_unavailable() -> None:
    with pytest.raises(PolicyServiceUnavailable):
        await get_policy(ERROR_POLICY_ID)


async def test_the_simulated_delays_fall_on_each_side_of_the_default_limit() -> None:
    limit = Settings(_env_file=None).policy_api_timeout_seconds

    assert SLOW_SECONDS < limit < TIMEOUT_SECONDS
