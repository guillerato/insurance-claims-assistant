"""The address in QDRANT_URL is the one the clients call. No socket is opened."""

import httpx
import pytest
from pydantic import HttpUrl
from qdrant_client import AsyncQdrantClient, QdrantClient

from claims_assistant.rag.client import qdrant_options

ADDRESSES = [
    ("https://q.example.com:443", "https://q.example.com/collections"),
    ("https://q.example.com", "https://q.example.com/collections"),
    ("http://q.example.com:80", "http://q.example.com/collections"),
    ("http://qdrant:6333", "http://qdrant:6333/collections"),
    ("https://q.example.com:8443/search", "https://q.example.com:8443/search/collections"),
]


class Recorder:
    """Answers with no collections and keeps the address of each request."""

    def __init__(self) -> None:
        self.urls: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.urls.append(str(request.url))
        return httpx.Response(200, json={"result": {"collections": []}, "status": "ok", "time": 0})


@pytest.mark.parametrize(("setting", "called"), ADDRESSES)
def test_the_client_calls_the_configured_address(setting: str, called: str) -> None:
    server = Recorder()
    options = qdrant_options(HttpUrl(setting))

    QdrantClient(**options, transport=httpx.MockTransport(server)).get_collections()

    assert server.urls == [called]


@pytest.mark.anyio
@pytest.mark.parametrize(("setting", "called"), ADDRESSES)
async def test_the_async_client_calls_the_same_address(setting: str, called: str) -> None:
    server = Recorder()
    options = qdrant_options(HttpUrl(setting))

    await AsyncQdrantClient(**options, transport=httpx.MockTransport(server)).get_collections()

    assert server.urls == [called]
