from collections.abc import Callable
from pathlib import Path

import pytest
from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from claims_assistant.config import Settings
from claims_assistant.rag import ingest
from claims_assistant.rag.index import collection_name
from tests.fakes.embedding import FakeEmbedding


class Clock:
    """Time that only passes when the code sleeps."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


class StartingQdrant:
    """Fails `failures` times, then answers."""

    def __init__(self, failures: float, error: Exception) -> None:
        self.failures = failures
        self.error = error
        self.calls = 0

    def get_collections(self) -> None:
        self.calls += 1
        if self.calls <= self.failures:
            raise self.error


REFUSED = ResponseHandlingException(ConnectionRefusedError("connection refused"))


def test_waits_until_qdrant_answers() -> None:
    clock, qdrant = Clock(), StartingQdrant(5, REFUSED)

    ingest.wait_for_qdrant(qdrant, clock=clock, sleep=clock.sleep)

    assert qdrant.calls == 6


def test_gives_up_when_qdrant_never_answers() -> None:
    clock, qdrant = Clock(), StartingQdrant(float("inf"), REFUSED)

    with pytest.raises(ingest.IngestionError, match="connection refused"):
        ingest.wait_for_qdrant(qdrant, clock=clock, sleep=clock.sleep)

    assert clock.now == pytest.approx(ingest.WAIT_SECONDS, abs=1)


def test_does_not_retry_an_answer_that_is_an_error() -> None:
    clock = Clock()
    denied = UnexpectedResponse(403, "Forbidden", b"", headers=None)  # type: ignore[arg-type]
    qdrant = StartingQdrant(float("inf"), denied)

    with pytest.raises(UnexpectedResponse):
        ingest.wait_for_qdrant(qdrant, clock=clock, sleep=clock.sleep)

    assert qdrant.calls == 1


@pytest.fixture
def open_qdrant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[[], QdrantClient]:
    """Run the command on a Qdrant kept in a folder, with the fake embedding."""

    def open_client(**_: object) -> QdrantClient:
        return QdrantClient(path=str(tmp_path / "qdrant"))

    monkeypatch.setattr(ingest, "QdrantClient", open_client)
    monkeypatch.setattr(ingest, "FastEmbedEmbedding", lambda path: FakeEmbedding())
    return open_client


def count(open_client: Callable[[], QdrantClient]) -> int:
    client = open_client()
    try:
        return client.count(collection_name(FakeEmbedding())).count
    finally:
        client.close()


def test_the_command_can_be_repeated(
    open_qdrant: Callable[[], QdrantClient], capsys: pytest.CaptureFixture[str]
) -> None:
    settings = Settings(_env_file=None)

    assert [ingest.main(settings), ingest.main(settings)] == [0, 0]

    assert capsys.readouterr().out.splitlines() == ["118 clauses indexed, 0 deleted"] * 2
    assert count(open_qdrant) == 118


@pytest.mark.parametrize("text", [None, "Sin cláusulas."], ids=["missing", "invalid"])
def test_an_unusable_wording_leaves_the_index_as_it_was(
    open_qdrant: Callable[[], QdrantClient],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    text: str | None,
) -> None:
    settings = Settings(_env_file=None)
    ingest.main(settings)
    path = tmp_path / "wording.md"
    if text is not None:
        path.write_text(text, encoding="utf-8")

    assert ingest.main(settings.model_copy(update={"policy_wording_path": path})) == 1

    assert str(path) in capsys.readouterr().err
    assert count(open_qdrant) == 118


def test_a_missing_model_is_reported_without_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = Settings(_env_file=None, embedding_model_path=tmp_path)

    assert ingest.main(settings) == 1

    assert "download_model" in capsys.readouterr().err
