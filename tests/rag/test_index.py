from uuid import UUID, uuid4

import pytest
from llama_index.core.schema import MetadataMode
from llama_index.core.vector_stores.utils import metadata_dict_to_node
from qdrant_client import QdrantClient

from claims_assistant.domain import Clause
from claims_assistant.rag.index import build_nodes, collection_name, index_clauses
from tests.conftest import service_address
from tests.fakes.embedding import FakeEmbedding

GLASS = Clause(clause_id="4.1.1", title="Rotura de lunas", text="La Aseguradora paga las lunas.")


def test_a_node_keeps_the_clause_id_title_and_text() -> None:
    [node] = build_nodes([GLASS])

    assert node.metadata == {"clause_id": "4.1.1", "title": "Rotura de lunas"}
    assert node.text == "La Aseguradora paga las lunas."


def test_the_title_is_embedded_and_the_clause_id_is_not() -> None:
    [node] = build_nodes([GLASS])

    embedded = node.get_content(MetadataMode.EMBED)

    assert embedded == "Rotura de lunas\n\nLa Aseguradora paga las lunas."


def test_the_node_id_is_a_uuid_that_depends_only_on_the_clause_id() -> None:
    changed = GLASS.model_copy(update={"title": "Lunas", "text": "Otro texto."})
    other = GLASS.model_copy(update={"clause_id": "4.1.2"})

    [first, second, third] = build_nodes([GLASS, changed, other])

    assert UUID(first.node_id)  # Qdrant accepts no other kind of text ID
    assert first.node_id == second.node_id != third.node_id


def stored(client: QdrantClient, collection: str | None = None) -> dict[str, str]:
    """Clause ID and text of every point."""
    points, _ = client.scroll(collection or collection_name(FakeEmbedding()), limit=1000)
    nodes = [metadata_dict_to_node(point.payload or {}) for point in points]
    assert len({node.metadata["clause_id"] for node in nodes}) == len(points)
    return {node.metadata["clause_id"]: node.get_content() for node in nodes}


def test_indexing_twice_leaves_one_point_per_clause(clauses: list[Clause]) -> None:
    client = QdrantClient(":memory:")

    first = index_clauses(clauses, client, FakeEmbedding())
    second = index_clauses(clauses, client, FakeEmbedding())

    assert (first, second) == (0, 0)
    assert stored(client) == {clause.clause_id: clause.text for clause in clauses}


def test_the_collection_is_named_after_the_model() -> None:
    embedding = FakeEmbedding(model_name="jinaai/jina-embeddings-v2-base-es")

    assert collection_name(embedding) == "policy_wording--jinaai-jina-embeddings-v2-base-es"


def test_each_model_keeps_its_own_index() -> None:
    """Going back to an older image finds the index of its model, whatever its vector size."""
    client = QdrantClient(":memory:")
    old = FakeEmbedding(model_name="old", dimensions=128)
    new = FakeEmbedding(model_name="new", dimensions=256)
    index_clauses([GLASS], client, old)

    index_clauses([GLASS.model_copy(update={"text": "Texto nuevo."})], client, new)

    assert stored(client, collection_name(old)) == {"4.1.1": GLASS.text}
    assert stored(client, collection_name(new)) == {"4.1.1": "Texto nuevo."}


def test_a_changed_clause_replaces_the_old_text() -> None:
    client = QdrantClient(":memory:")
    index_clauses([GLASS], client, FakeEmbedding())

    index_clauses([GLASS.model_copy(update={"text": "Texto nuevo."})], client, FakeEmbedding())

    assert stored(client) == {"4.1.1": "Texto nuevo."}


def test_a_clause_deleted_from_the_wording_leaves_the_index(clauses: list[Clause]) -> None:
    client = QdrantClient(":memory:")
    index_clauses(clauses, client, FakeEmbedding())

    deleted = index_clauses(clauses[1:], client, FakeEmbedding())

    assert deleted == 1
    assert stored(client) == {clause.clause_id: clause.text for clause in clauses[1:]}


@pytest.mark.integration("qdrant")
def test_a_real_server_also_keeps_only_the_current_clauses(clauses: list[Clause]) -> None:
    client = QdrantClient(url=f"http://{service_address('qdrant')}")
    name = f"test-{uuid4()}"
    try:
        index_clauses(clauses, client, FakeEmbedding(), collection=name)
        assert index_clauses(clauses, client, FakeEmbedding(), collection=name) == 0
        assert len(stored(client, name)) == len(clauses)

        assert index_clauses(clauses[1:], client, FakeEmbedding(), collection=name) == 1
        assert clauses[0].clause_id not in stored(client, name)
    finally:
        client.delete_collection(name)
        client.close()
