"""Index the policy wording in Qdrant: `python -m claims_assistant.rag.ingest`.

Safe to repeat: the index ends up with exactly the clauses of the wording. Exits with 1 and a
message if the wording, the model or Qdrant is not usable.
"""

import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ApiException, ResponseHandlingException

from claims_assistant.config import Settings
from claims_assistant.domain import Clause, parse_policy_wording
from claims_assistant.rag.client import qdrant_options
from claims_assistant.rag.embedding import EmbeddingModelError, FastEmbedEmbedding
from claims_assistant.rag.index import index_clauses

# Qdrant and this command start together in docker compose.
WAIT_SECONDS = 60.0
_RETRY_SECONDS = 1.0


class IngestionError(RuntimeError):
    """The wording could not be indexed."""


class _Qdrant(Protocol):
    def get_collections(self) -> object: ...


def wait_for_qdrant(
    client: _Qdrant,
    *,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Return once Qdrant answers. Only failures to connect are retried, for `WAIT_SECONDS`."""
    deadline = clock() + WAIT_SECONDS
    while True:
        try:
            client.get_collections()
        except ResponseHandlingException as error:  # no answer, unlike an HTTP error
            if clock() >= deadline:
                raise IngestionError(
                    f"Qdrant did not answer in {WAIT_SECONDS:.0f} s: {error}"
                ) from error
            sleep(_RETRY_SECONDS)
        else:
            return


def _load_clauses(path: Path) -> list[Clause]:
    try:
        return parse_policy_wording(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:  # ValueError includes text that is not UTF-8
        raise IngestionError(f"cannot load the policy wording from {path}: {error}") from error


def main(settings: Settings | None = None) -> int:
    settings = settings or Settings()
    try:
        # Everything that can fail without Qdrant goes first, so the index is not half-changed.
        clauses = _load_clauses(settings.policy_wording_path)
        embedding = FastEmbedEmbedding(settings.embedding_model_path)
        client = QdrantClient(**qdrant_options(settings.qdrant_url))
        try:
            wait_for_qdrant(client)
            deleted = index_clauses(clauses, client, embedding)
        finally:
            client.close()
    except (IngestionError, EmbeddingModelError, ApiException) as error:
        print(f"ingestion failed: {error}", file=sys.stderr)
        return 1
    print(f"{len(clauses)} clauses indexed, {deleted} deleted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
