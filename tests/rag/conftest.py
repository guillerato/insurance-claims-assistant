"""The real policy wording and the real embedding model, loaded once."""

from pathlib import Path

import pytest

from claims_assistant.domain import Clause, parse_policy_wording
from claims_assistant.rag.download_model import DEFAULT_MODEL_PATH
from claims_assistant.rag.embedding import FastEmbedEmbedding

WORDING_PATH = Path("data/policy_wording/condiciones-generales-auto.md")


@pytest.fixture(scope="session")
def clauses() -> list[Clause]:
    return parse_policy_wording(WORDING_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def embedding() -> FastEmbedEmbedding:
    """Only for tests marked `integration("model")`."""
    return FastEmbedEmbedding(DEFAULT_MODEL_PATH)
