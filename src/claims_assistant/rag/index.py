"""The policy wording as a Qdrant collection with one point per clause."""

import re
from collections.abc import Sequence
from uuid import UUID, uuid5

from llama_index.core.base.embeddings.base import BaseEmbedding
from llama_index.core.schema import TextNode
from llama_index.vector_stores.qdrant import QdrantVectorStore
from qdrant_client import QdrantClient

from claims_assistant.domain import Clause

# Any fixed UUID works. Changing it would give every clause a new point ID.
_ID_NAMESPACE = UUID("8a3f1c52-6f0e-4f7b-9d55-3f0f6c1f7f08")


def collection_name(embedding: BaseEmbedding) -> str:
    """Name the collection after the model, because vectors of two models cannot be mixed.

    The ingestion and the retriever both take the name from here. After going back to an older
    image, its model still finds its own index.
    """
    return "policy_wording--" + re.sub(r"[^A-Za-z0-9._-]+", "-", embedding.model_name)


def build_nodes(clauses: Sequence[Clause]) -> list[TextNode]:
    """Turn each clause into a node whose ID depends only on the clause ID."""
    return [
        TextNode(
            id_=str(uuid5(_ID_NAMESPACE, clause.clause_id)),
            text=clause.text,
            metadata={"clause_id": clause.clause_id, "title": clause.title},
            # What gets embedded is the title and the text: the ID says nothing about the content.
            excluded_embed_metadata_keys=["clause_id"],
            metadata_template="{value}",
        )
        for clause in clauses
    ]


def index_clauses(
    clauses: Sequence[Clause],
    client: QdrantClient,
    embedding: BaseEmbedding,
    *,
    collection: str | None = None,
) -> int:
    """Make the model's collection hold exactly these clauses; return how many old ones it deleted.

    A clause keeps its point ID, so a second run overwrites instead of adding. New clauses are
    written before old ones are deleted: the index is never empty, and a run that stops halfway is
    completed by the next one. `collection` replaces the usual name, for tests.
    """
    store = QdrantVectorStore(
        collection_name=collection or collection_name(embedding), client=client
    )
    current = set(store.add(list(embedding(build_nodes(clauses)))))
    old = {node.node_id for node in store.get_nodes()} - current
    if old:
        store.delete_nodes(list(old))
    return len(old)
