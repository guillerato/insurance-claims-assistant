"""Embedding double: texts that share words get similar vectors. No model, no download."""

import re
from zlib import crc32

from llama_index.core.base.embeddings.base import BaseEmbedding, Embedding

DIMENSIONS = 256


class FakeEmbedding(BaseEmbedding):
    model_name: str = "fake/words"
    dimensions: int = DIMENSIONS

    def _get_text_embedding(self, text: str) -> Embedding:
        vector = [0.0] * self.dimensions
        for word in re.findall(r"\w+", text.lower()):
            vector[crc32(word.encode()) % self.dimensions] += 1.0
        return vector

    def _get_query_embedding(self, query: str) -> Embedding:
        return self._get_text_embedding(query)

    async def _aget_query_embedding(self, query: str) -> Embedding:
        return self._get_text_embedding(query)
