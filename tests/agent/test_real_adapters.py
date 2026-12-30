"""The graph with the real adapters instead of doubles, still without a key, a socket or a model.

mypy also checks here that the real classes fit `TriageContext`.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
import pytest
from llama_index.vector_stores.qdrant import QdrantVectorStore
from qdrant_client import AsyncQdrantClient

from claims_assistant.adapters.anthropic_classifier import AnthropicClassifier
from claims_assistant.adapters.anthropic_writer import AnthropicJustificationWriter
from claims_assistant.adapters.policy_client import PolicyClient
from claims_assistant.agent.state import StepStatus
from claims_assistant.domain import ReviewReason
from claims_assistant.rag.index import build_nodes, collection_name
from claims_assistant.rag.retriever import ClauseRetriever
from mock_services.policy_api.app import PolicyApiSettings, create_app
from tests.agent.bench import CLAUSES, COLLISION, DATA_DIR, Bench, raw_claim, statuses, step
from tests.fakes.classifier import FakeClassifier
from tests.fakes.embedding import FakeEmbedding

pytestmark = pytest.mark.anyio


@asynccontextmanager
async def real_bench() -> AsyncIterator[Bench]:
    """The simulated policy API in process, Qdrant in memory and no Anthropic key."""
    qdrant = AsyncQdrantClient(":memory:")
    embedding = FakeEmbedding()
    store = QdrantVectorStore(collection_name(embedding), aclient=qdrant)
    await store.async_add(list(embedding(build_nodes(list(CLAUSES.values())))))
    api = create_app(PolicyApiSettings(policies_dir=DATA_DIR / "policies"))
    transport = httpx.ASGITransport(app=api)
    async with httpx.AsyncClient(transport=transport, base_url="http://policy-api") as http:
        yield Bench(
            classifier=AnthropicClassifier(None, model="unused"),
            policies=PolicyClient(http),
            retriever=ClauseRetriever(qdrant, embedding),
            writer=AnthropicJustificationWriter(None, model="unused", clauses=CLAUSES.values()),
        )


async def test_without_an_api_key_a_claim_goes_to_review() -> None:
    async with real_bench() as bench:
        output = await bench.run(raw_claim(COLLISION))

    assert output["result"].review_reason is ReviewReason.SERVICE_UNAVAILABLE
    assert step(output, "extract_facts").detail == "ClassifierUnavailable"


async def test_the_real_policy_client_and_retriever_reach_the_writer() -> None:
    """Only the classifier is a double. The writer has no key, so the case stops there."""
    async with real_bench() as bench:
        bench.classifier = FakeClassifier()
        output = await bench.run(raw_claim(COLLISION))

    assert statuses(output["steps"]) == [
        ("validate_claim", StepStatus.OK),
        ("extract_facts", StepStatus.OK),
        ("look_up_policy", StepStatus.OK),
        ("apply_rules", StepStatus.OK),
        ("retrieve_clauses", StepStatus.OK),
        ("write_justification", StepStatus.REVIEW),
        ("send_to_review", StepStatus.OK),
    ]
    assert step(output, "write_justification").detail == "WriterUnavailable"
