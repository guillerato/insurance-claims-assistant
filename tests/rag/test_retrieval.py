"""Retrieval quality on the real wording, with the real model and a real Qdrant (ADR-0016)."""

import json
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from qdrant_client import AsyncQdrantClient, QdrantClient

from claims_assistant.domain import Clause
from claims_assistant.rag.embedding import FastEmbedEmbedding
from claims_assistant.rag.index import index_clauses
from claims_assistant.rag.retriever import ClauseRetriever
from tests.conftest import service_address

pytestmark = [pytest.mark.anyio, pytest.mark.integration("qdrant", "model")]

# Shared with evals/compare_embeddings.py. The expected clauses were fixed before any model ran:
# when a case fails, look at the retrieval, not at the case.
CASES = json.loads(Path("evals/retrieval_cases.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def collection(clauses: list[Clause], embedding: FastEmbedEmbedding) -> Iterator[str]:
    """Index the wording in a collection of its own, so the developer's index is never touched."""
    name = f"test-{uuid4()}"
    client = QdrantClient(url=f"http://{service_address('qdrant')}")
    try:
        index_clauses(clauses, client, embedding, collection=name)
        yield name
    finally:
        client.delete_collection(name)
        client.close()


@pytest.mark.parametrize(
    ("query", "clause_id"),
    [pytest.param(case["short"], case["expected"], id=case["id"]) for case in CASES],
)
async def test_the_expected_clause_is_in_the_top_5(
    collection: str, embedding: FastEmbedEmbedding, query: str, clause_id: str
) -> None:
    client = AsyncQdrantClient(url=f"http://{service_address('qdrant')}")
    try:
        retriever = ClauseRetriever(client, embedding, collection=collection)
        hits = await retriever.retrieve(query, k=5)
    finally:
        await client.close()

    assert clause_id in [hit.clause_id for hit in hits]
