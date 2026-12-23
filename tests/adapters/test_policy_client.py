"""The policy service client: which failures are retried, for how long, and the error they end in.

No test opens a socket: `httpx.MockTransport` answers in process. `MockTransport` does not apply
httpx timeouts either, so only the client's own limit can stop a server that never finishes.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable

import httpx
import pytest

from claims_assistant.adapters.policy_client import (
    PolicyClient,
    PolicyInvalid,
    PolicyNotFound,
    PolicyServiceUnavailable,
)
from claims_assistant.domain import CoverageTier

pytestmark = pytest.mark.anyio

POLICY: dict[str, object] = {
    "policy_id": "TEST-1",
    "coverage_tier": "comprehensive",
    "deductible_eur": 300,
    "valid_from": "2026-01-01",
    "valid_to": "2026-12-31",
    "vehicle": {"licence_plate": "1234BCD", "make": "Seat", "model": "Ibiza"},
}

type Step = httpx.Response | Exception | Callable[[], Awaitable[httpx.Response]]


class FakeServer:
    """Plays one step per request, repeating the last one, and records requests and backoff."""

    def __init__(self, *steps: Step) -> None:
        self._steps = steps
        self.requests: list[httpx.Request] = []
        self.delays: list[float] = []

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        step = self._steps[min(len(self.requests), len(self._steps) - 1)]
        self.requests.append(request)
        if isinstance(step, Exception):
            raise step
        if isinstance(step, httpx.Response):
            return step
        return await step()

    async def _sleep(self, seconds: float) -> None:
        self.delays.append(seconds)

    async def get_policy(
        self, policy_id: str = "TEST-1", *, attempt_timeout: float = 3.0
    ) -> object:
        transport = httpx.MockTransport(self._handle)
        async with httpx.AsyncClient(transport=transport, base_url="http://policies.test") as http:
            client = PolicyClient(http, attempt_timeout=attempt_timeout, sleep=self._sleep)
            return await client.get_policy(policy_id)


async def test_returns_the_policy() -> None:
    server = FakeServer(httpx.Response(200, json=POLICY))
    transport = httpx.MockTransport(server._handle)

    async with httpx.AsyncClient(transport=transport, base_url="http://policies.test") as http:
        policy = await PolicyClient(http).get_policy("TEST-1")

    assert policy.policy_id == "TEST-1"
    assert policy.coverage_tier is CoverageTier.COMPREHENSIVE
    assert [str(request.url) for request in server.requests] == [
        "http://policies.test/policies/TEST-1"
    ]


async def test_404_is_policy_not_found_without_a_retry() -> None:
    server = FakeServer(httpx.Response(404))

    with pytest.raises(PolicyNotFound):
        await server.get_policy()

    assert len(server.requests) == 1
    assert server.delays == []


async def test_a_500_is_retried_and_can_succeed() -> None:
    server = FakeServer(httpx.Response(500), httpx.Response(200, json=POLICY))

    await server.get_policy()

    assert len(server.requests) == 2
    assert server.delays == [0.5]


@pytest.mark.parametrize(
    "failure",
    [
        httpx.ReadTimeout("slow"),
        httpx.ConnectTimeout("slow"),
        httpx.ConnectError("refused"),
        httpx.RemoteProtocolError("cut"),
        httpx.Response(500),
        httpx.Response(503),
    ],
    ids=["read-timeout", "connect-timeout", "refused", "cut", "500", "503"],
)
async def test_a_lasting_failure_ends_in_unavailable_after_two_retries(failure: Step) -> None:
    server = FakeServer(failure)

    with pytest.raises(PolicyServiceUnavailable):
        await server.get_policy()

    assert len(server.requests) == 3
    assert server.delays == [0.5, 1.0]


async def _never_answers() -> httpx.Response:
    await asyncio.Event().wait()
    raise AssertionError("unreachable")


async def _stalls_in_the_body() -> httpx.Response:
    async def body() -> AsyncIterator[bytes]:
        yield b'{"policy_id": '
        await asyncio.Event().wait()

    return httpx.Response(200, content=body())


@pytest.mark.parametrize("server_step", [_never_answers, _stalls_in_the_body])
async def test_the_limit_covers_the_whole_attempt(server_step: Step) -> None:
    server = FakeServer(server_step)

    # Without the client's own limit the test would hang; the guard makes it fail instead.
    async with asyncio.timeout(1):
        with pytest.raises(PolicyServiceUnavailable):
            await server.get_policy(attempt_timeout=0.01)

    assert len(server.requests) == 3
    assert server.delays == [0.5, 1.0]


async def test_each_attempt_has_its_own_limit() -> None:
    server = FakeServer(_never_answers, httpx.Response(200, json=POLICY))

    async with asyncio.timeout(1):
        await server.get_policy(attempt_timeout=0.01)

    assert len(server.requests) == 2


@pytest.mark.parametrize("status", [302, 400, 401, 422, 429])
async def test_other_statuses_are_unavailable_without_a_retry(status: int) -> None:
    server = FakeServer(httpx.Response(status))

    with pytest.raises(PolicyServiceUnavailable):
        await server.get_policy()

    assert len(server.requests) == 1


async def test_a_response_that_cannot_be_decoded_is_unavailable_without_a_retry() -> None:
    async def not_gzip() -> httpx.Response:
        async def body() -> AsyncIterator[bytes]:
            yield b"not gzip"

        return httpx.Response(200, headers={"content-encoding": "gzip"}, content=body())

    server = FakeServer(not_gzip)

    with pytest.raises(PolicyServiceUnavailable):
        await server.get_policy()

    assert len(server.requests) == 1


async def test_an_id_too_long_for_a_url_is_unavailable() -> None:
    server = FakeServer(httpx.Response(200, json=POLICY))

    with pytest.raises(PolicyServiceUnavailable):
        await server.get_policy("9" * 70_000)

    assert server.requests == []


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, json={k: v for k, v in POLICY.items() if k != "coverage_tier"}),
        httpx.Response(200, json=POLICY | {"coverage_tier": "platinum"}),
        httpx.Response(200, json=POLICY | {"policy_id": "TEST-2"}),
        httpx.Response(200, text="<html>"),
        httpx.Response(200),
    ],
    ids=["missing-field", "invalid-value", "another-policy", "not-json", "empty"],
)
async def test_an_unusable_policy_is_invalid_without_a_retry(response: httpx.Response) -> None:
    server = FakeServer(response)

    with pytest.raises(PolicyInvalid):
        await server.get_policy()

    assert len(server.requests) == 1


@pytest.mark.parametrize("policy_id", [".", ".."])
async def test_dot_ids_are_not_found_without_a_request(policy_id: str) -> None:
    """Escaping leaves them as they are, and httpx would resolve them to `/policies` and `/`."""
    server = FakeServer(httpx.Response(200, json=POLICY))

    with pytest.raises(PolicyNotFound):
        await server.get_policy(policy_id)

    assert server.requests == []


@pytest.mark.parametrize(
    ("policy_id", "path"),
    [
        ("../health", b"/policies/..%2Fhealth"),
        ("a?b=c", b"/policies/a%3Fb%3Dc"),
        ("a#b", b"/policies/a%23b"),
        ("%2e%2e", b"/policies/%252e%252e"),
    ],
)
async def test_an_id_cannot_leave_the_policies_path(policy_id: str, path: bytes) -> None:
    server = FakeServer(httpx.Response(404))

    with pytest.raises(PolicyNotFound):
        await server.get_policy(policy_id)

    assert [request.url.raw_path for request in server.requests] == [path]
