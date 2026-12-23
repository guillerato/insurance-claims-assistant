"""How to reach Qdrant, for the ingestion's client and the retriever's asynchronous one."""

from typing import TypedDict

from pydantic import HttpUrl


class QdrantOptions(TypedDict):
    """Arguments that `QdrantClient` and `AsyncQdrantClient` share."""

    url: str
    port: int | None
    check_compatibility: bool


def qdrant_options(url: HttpUrl) -> QdrantOptions:
    """Turn the QDRANT_URL setting into client arguments: `QdrantClient(**qdrant_options(url))`.

    The port goes apart because `HttpUrl` leaves out 80 and 443 when it becomes text, and the
    clients would then use 6333. A URL without a port means the usual one for http or https.
    """
    return {
        "url": str(url),
        "port": url.port,
        "check_compatibility": False,  # it would call the server when the client is created
    }
