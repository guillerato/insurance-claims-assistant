"""Search for the clauses that support a justification. They never decide the verdict (ADR-0008)."""

import asyncio

from llama_index.core.base.embeddings.base import BaseEmbedding
from llama_index.core.vector_stores.types import VectorStoreQuery
from llama_index.vector_stores.qdrant import QdrantVectorStore
from qdrant_client import AsyncQdrantClient

from claims_assistant.domain import ClauseId
from claims_assistant.domain.base import DomainModel, NonBlankStr
from claims_assistant.rag.index import collection_name


class RetrievalError(Exception):
    """No clauses could be retrieved. The justification then relies on the rule's clause alone."""


class ClauseHit(DomainModel):
    """A clause found by the search, with its cosine similarity to the query."""

    clause_id: ClauseId
    text: NonBlankStr
    score: float


class ClauseRetriever:
    """Finds clauses by meaning. The caller owns `client`; `embedding` arrives already loaded."""

    def __init__(
        self,
        client: AsyncQdrantClient,
        embedding: BaseEmbedding,
        *,
        collection: str | None = None,
        timeout: float = 3.0,
    ) -> None:
        self._store = QdrantVectorStore(
            collection_name=collection or collection_name(embedding), aclient=client
        )
        self._embedding = embedding
        self._timeout = timeout

    async def retrieve(self, query: str, k: int) -> list[ClauseHit]:
        """Return the `k` clauses closest to `query`, best first, or raise a `RetrievalError`.

        `query` should be short and in insurance terms: a policyholder's own words find the right
        clause far less often (ADR-0016).
        """
        if k < 1:
            raise ValueError(f"k must be at least 1, got {k}")
        try:
            async with asyncio.timeout(self._timeout):
                hits = await self._search(query, k)
        # Broad on purpose: retrieval is optional, so no failure of Qdrant or the model may get out
        # as anything else.
        except Exception as error:
            raise RetrievalError(f"{type(error).__name__}: {error}") from error
        if not hits:
            raise RetrievalError("the index is empty; run `python -m claims_assistant.rag.ingest`")
        return hits

    async def _search(self, query: str, k: int) -> list[ClauseHit]:
        vector = await self._embedding.aget_query_embedding(query)
        result = await self._store.aquery(
            VectorStoreQuery(query_embedding=vector, similarity_top_k=k)
        )
        return [
            ClauseHit(clause_id=node.metadata["clause_id"], text=node.get_content(), score=score)
            for node, score in zip(result.nodes or [], result.similarities or [], strict=True)
        ]
