"""Retriever double: returns the clause IDs the test gives it, or raises the error. No Qdrant."""

from claims_assistant.domain import ClauseId
from claims_assistant.rag.retriever import ClauseHit, RetrievalError


class FakeClauseSearch:
    """Like the real one, it returns at most `k` clauses."""

    def __init__(self, result: tuple[ClauseId, ...] | RetrievalError = ()) -> None:
        self._result = result
        self.calls: list[tuple[str, int]] = []

    async def retrieve(self, query: str, k: int) -> list[ClauseHit]:
        self.calls.append((query, k))
        if isinstance(self._result, RetrievalError):
            raise self._result
        return [
            ClauseHit(clause_id=clause_id, text="Texto del índice, que no se usa.", score=0.5)
            for clause_id in self._result[:k]
        ]
