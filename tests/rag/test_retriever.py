"""The retriever against an in-memory Qdrant: results, and a single error type for every failure."""

import asyncio

import httpx
import pytest
from llama_index.core.base.embeddings.base import Embedding
from llama_index.vector_stores.qdrant import QdrantVectorStore
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, VectorParams

from claims_assistant.domain import Clause
from claims_assistant.rag.index import build_nodes, collection_name
from claims_assistant.rag.retriever import ClauseRetriever, RetrievalError
from tests.fakes.embedding import DIMENSIONS, FakeEmbedding

pytestmark = pytest.mark.anyio

CLAUSES = [
    Clause(clause_id="4.1.1", title="Rotura de lunas", text="Paga las lunas rotas."),
    Clause(clause_id="6.1.1", title="Daños por granizo", text="Paga los daños del granizo."),
    Clause(clause_id="5.1.1", title="Robo del vehículo", text="Paga el vehículo robado."),
]


class BrokenEmbedding(FakeEmbedding):
    async def _aget_query_embedding(self, query: str) -> Embedding:
        raise RuntimeError("onnxruntime failed")


class SlowEmbedding(FakeEmbedding):
    async def _aget_query_embedding(self, query: str) -> Embedding:
        await asyncio.sleep(30)
        raise AssertionError("the time limit did not stop the query")


async def indexed_client() -> AsyncQdrantClient:
    client = AsyncQdrantClient(":memory:")
    store = QdrantVectorStore(collection_name(FakeEmbedding()), aclient=client)
    await store.async_add(list(FakeEmbedding()(build_nodes(CLAUSES))))
    return client


async def test_returns_the_k_closest_clauses_best_first() -> None:
    retriever = ClauseRetriever(await indexed_client(), FakeEmbedding())

    hits = await retriever.retrieve("daños por granizo", k=2)

    assert len(hits) == 2
    assert (hits[0].clause_id, hits[0].text) == ("6.1.1", "Paga los daños del granizo.")
    assert hits[0].score > hits[1].score


async def test_k_below_one_is_a_programming_error() -> None:
    retriever = ClauseRetriever(await indexed_client(), FakeEmbedding())

    with pytest.raises(ValueError, match="k must be"):
        await retriever.retrieve("granizo", k=0)


async def test_an_index_that_does_not_exist_is_a_retrieval_error() -> None:
    retriever = ClauseRetriever(AsyncQdrantClient(":memory:"), FakeEmbedding())

    with pytest.raises(RetrievalError):
        await retriever.retrieve("granizo", k=5)


async def test_an_empty_index_is_a_retrieval_error() -> None:
    client = AsyncQdrantClient(":memory:")
    await client.create_collection(
        collection_name(FakeEmbedding()),
        vectors_config=VectorParams(size=DIMENSIONS, distance=Distance.COSINE),
    )

    with pytest.raises(RetrievalError, match=r"claims_assistant\.rag\.ingest"):
        await ClauseRetriever(client, FakeEmbedding()).retrieve("granizo", k=5)


async def test_a_failing_model_is_a_retrieval_error() -> None:
    retriever = ClauseRetriever(await indexed_client(), BrokenEmbedding())

    with pytest.raises(RetrievalError, match="onnxruntime failed"):
        await retriever.retrieve("granizo", k=5)


async def test_a_query_over_the_time_limit_is_a_retrieval_error() -> None:
    retriever = ClauseRetriever(await indexed_client(), SlowEmbedding(), timeout=0.01)

    with pytest.raises(RetrievalError, match="TimeoutError"):
        await retriever.retrieve("granizo", k=5)


async def test_works_again_once_qdrant_is_back() -> None:
    """The first failure must not leave the retriever unusable."""

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    client = AsyncQdrantClient(
        url="http://qdrant:6333",
        check_compatibility=False,
        transport=httpx.MockTransport(refuse),
    )
    retriever = ClauseRetriever(client, FakeEmbedding())
    with pytest.raises(RetrievalError, match="connection refused"):
        await retriever.retrieve("granizo", k=5)

    client._client = (await indexed_client())._client
    assert (await retriever.retrieve("granizo", k=1))[0].clause_id == "6.1.1"
