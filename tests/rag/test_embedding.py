from pathlib import Path

import pytest

from claims_assistant.rag.download_model import MODEL_FILES
from claims_assistant.rag.embedding import EmbeddingModelError, FastEmbedEmbedding


@pytest.mark.integration("model")
def test_vectors_have_768_dimensions(embedding: FastEmbedEmbedding) -> None:
    assert len(embedding.get_query_embedding("granizo")) == 768


def test_a_missing_model_says_how_to_download_it(tmp_path: Path) -> None:
    with pytest.raises(EmbeddingModelError, match=r"claims_assistant\.rag\.download_model"):
        FastEmbedEmbedding(tmp_path)


def test_the_model_is_loaded_on_construction_and_not_by_the_first_query(tmp_path: Path) -> None:
    """A model that cannot be loaded fails here, so loading never eats into a query's time limit."""
    for name in MODEL_FILES:
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text("{}")

    with pytest.raises(EmbeddingModelError, match="cannot load"):
        FastEmbedEmbedding(tmp_path)
