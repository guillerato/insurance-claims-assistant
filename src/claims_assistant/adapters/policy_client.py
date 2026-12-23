"""Client for the policy service.

Every failure becomes a `PolicyServiceError`, so the caller can send the claim to human review
(ADR-0014). A lookup takes at most three attempts and the two waits between them: 10.5 s with the
default limit of 3 s per attempt.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from urllib.parse import quote

import httpx
from pydantic import ValidationError

from claims_assistant.domain import Policy

logger = logging.getLogger(__name__)

# Waits before the second and the third attempt. Their number is the number of retries.
BACKOFF_SECONDS = (0.5, 1.0)


class PolicyServiceError(Exception):
    """The policy could not be obtained."""


class PolicyNotFound(PolicyServiceError):  # noqa: N818 (name fixed by issue #7)
    """The policy service does not know this policy ID."""


class PolicyInvalid(PolicyServiceError):  # noqa: N818 (matches the other two)
    """The service answered, but not with a usable policy for this ID.

    `__cause__` is the pydantic `ValidationError`, or None if the policy is a different one.
    """


class PolicyServiceUnavailable(PolicyServiceError):  # noqa: N818 (name fixed by issue #7)
    """The service failed, did not answer in time or rejected the request."""


class _TemporaryFailure(Exception):  # noqa: N818 (internal: never leaves this module)
    """An attempt failed in a way that may not happen again."""


class PolicyClient:
    """Looks up policies over HTTP. The caller owns `http`, which carries the base URL."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        attempt_timeout: float = 3.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._http = http
        self._attempt_timeout = attempt_timeout
        self._sleep = sleep

    async def get_policy(self, policy_id: str) -> Policy:
        """Return the policy, or raise a `PolicyServiceError`. Temporary failures are retried."""
        # `quote` leaves these as they are, and httpx would resolve them to another path.
        if policy_id in {".", ".."}:
            raise PolicyNotFound(f"no policy has the ID {policy_id!r}")

        for wait in (*BACKOFF_SECONDS, None):
            try:
                response = await self._attempt(policy_id)
            except _TemporaryFailure as failure:
                logger.warning("policy service attempt failed: %s", failure)
                if wait is None:
                    raise PolicyServiceUnavailable(str(failure)) from failure
                await self._sleep(wait)
            else:
                return _read_policy(policy_id, response)
        raise AssertionError("unreachable: the last attempt returns or raises")

    async def _attempt(self, policy_id: str) -> httpx.Response:
        path = f"policies/{quote(policy_id, safe='')}"
        try:
            # httpx timeouts apply to each operation, so a server that keeps sending a little would
            # never reach them. This limit covers the whole attempt, body included.
            async with asyncio.timeout(self._attempt_timeout):
                response = await self._http.get(path, timeout=self._attempt_timeout)
        except (TimeoutError, httpx.TransportError) as error:
            raise _TemporaryFailure(f"{type(error).__name__}: {error}") from error
        except (httpx.RequestError, httpx.InvalidURL) as error:
            raise PolicyServiceUnavailable(f"{type(error).__name__}: {error}") from error
        if response.is_server_error:
            raise _TemporaryFailure(f"HTTP {response.status_code}")
        return response


def _read_policy(policy_id: str, response: httpx.Response) -> Policy:
    if response.status_code == httpx.codes.NOT_FOUND:
        raise PolicyNotFound(f"no policy has the ID {policy_id!r}")
    if response.status_code != httpx.codes.OK:
        raise PolicyServiceUnavailable(f"unexpected HTTP {response.status_code}")
    try:
        policy = Policy.model_validate_json(response.content)
    except ValidationError as error:
        raise PolicyInvalid(f"the policy service sent an unusable policy: {error}") from error
    if policy.policy_id != policy_id:
        raise PolicyInvalid(f"asked for policy {policy_id!r} and got {policy.policy_id!r}")
    return policy
