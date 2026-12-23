"""LlamaIndex embedding over FastEmbed (ADR-0016).

`llama-index-embeddings-fastembed` does the same but does not support this Python version.
"""

import asyncio
from pathlib import Path

from fastembed import TextEmbedding
from llama_index.core.base.embeddings.base import BaseEmbedding, Embedding
from llama_index.core.bridge.pydantic import PrivateAttr

from claims_assistant.rag.download_model import MODEL_FILES, MODEL_REPO


class EmbeddingModelError(RuntimeError):
    """The embedding model cannot be loaded."""


class FastEmbedEmbedding(BaseEmbedding):
    """Embeds text in process, on the CPU. Never downloads anything."""

    _model: TextEmbedding = PrivateAttr()

    def __init__(self, model_path: Path) -> None:
        """Load the model from disk now, so that no query pays for it."""
        super().__init__(model_name=MODEL_REPO)
        missing = [name for name in MODEL_FILES if not (model_path / name).is_file()]
        if missing:
            raise EmbeddingModelError(
                f"the embedding model in {model_path} lacks {', '.join(missing)}; download it with "
                "`python -m claims_assistant.rag.download_model`"
            )
        try:
            self._model = TextEmbedding(
                MODEL_REPO,
                # Unused, but FastEmbed creates it, by default in the system's temporary folder.
                cache_dir=str(model_path),
                specific_model_path=str(model_path),
                cuda=False,
            )
        except Exception as error:  # onnxruntime and tokenizers raise types of their own
            raise EmbeddingModelError(f"cannot load the model in {model_path}: {error}") from error

    def _get_text_embeddings(self, texts: list[str]) -> list[Embedding]:
        return [vector.tolist() for vector in self._model.embed(texts)]

    def _get_text_embedding(self, text: str) -> Embedding:
        return self._get_text_embeddings([text])[0]

    def _get_query_embedding(self, query: str) -> Embedding:
        return self._get_text_embedding(query)

    async def _aget_query_embedding(self, query: str) -> Embedding:
        return await asyncio.to_thread(self._get_query_embedding, query)
