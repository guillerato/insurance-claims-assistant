"""Simulated policy API.

Served with `uvicorn --factory mock_services.policy_api.app:create_app`. It plays another company's
system, so it imports nothing from `claims_assistant` and returns the policy files as they are.

With `POLICY_API_FAILURE_MODE=true`, three reserved policy IDs always fail or answer slowly.
Failures are never random, so evals and the demo are repeatable.
"""

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from pydantic_settings import BaseSettings, SettingsConfigDict

ERROR_POLICY_ID = "POL-9500"
TIMEOUT_POLICY_ID = "POL-9504"
SLOW_POLICY_ID = "POL-9200"

# The client gives up on an attempt after 3 s by default: slow is below that, timeout far above.
SLOW_SECONDS = 1.0
TIMEOUT_SECONDS = 30.0


class PolicyApiSettings(BaseSettings):
    """Read from `POLICY_API_FAILURE_MODE` and `POLICY_API_POLICIES_DIR`."""

    model_config = SettingsConfigDict(env_prefix="POLICY_API_")

    failure_mode: bool = False
    policies_dir: Path = Path("data/policies")


def _load_policies(folder: Path) -> dict[str, dict[str, object]]:
    policies = [json.loads(path.read_text(encoding="utf-8")) for path in folder.glob("*.json")]
    if not policies:
        raise RuntimeError(f"no policies found in {folder}")
    return {policy["policy_id"]: policy for policy in policies}


def create_app(
    settings: PolicyApiSettings | None = None,
    *,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> FastAPI:
    """Build the service. Tests pass their own settings and a `sleep` that does not wait."""
    settings = settings or PolicyApiSettings()
    # Read once, so a policy ID from a request never reaches the file system.
    policies = _load_policies(settings.policies_dir)

    # An ID ending in a slash is an unknown policy (404), not a redirect to the ID without it.
    app = FastAPI(title="Simulated policy API", redirect_slashes=False)

    @app.get("/health")
    async def health() -> dict[str, Literal["ok"]]:
        return {"status": "ok"}

    @app.get("/policies/{policy_id}")
    async def get_policy(policy_id: str) -> dict[str, object]:
        if settings.failure_mode:
            await _fail_if_reserved(policy_id, sleep)
        policy = policies.get(policy_id)
        if policy is None:
            raise HTTPException(status_code=404, detail="policy not found")
        return policy

    return app


async def _fail_if_reserved(policy_id: str, sleep: Callable[[float], Awaitable[None]]) -> None:
    if policy_id == ERROR_POLICY_ID:
        raise HTTPException(status_code=500, detail="simulated failure")
    if policy_id == TIMEOUT_POLICY_ID:
        await sleep(TIMEOUT_SECONDS)
        raise HTTPException(status_code=504, detail="simulated timeout")
    if policy_id == SLOW_POLICY_ID:
        await sleep(SLOW_SECONDS)
