"""Download the embedding model (ADR-0016): `python -m claims_assistant.rag.download_model [dir]`.

The app only reads the model from disk, so this runs once: on a developer's machine, in CI and when
the Docker image is built. It imports nothing from the package, so the image can run this file on
its own and keep the model in a layer that code changes do not touch.
"""

import sys
from pathlib import Path

from huggingface_hub import snapshot_download

MODEL_REPO = "jinaai/jina-embeddings-v2-base-es"
MODEL_REVISION = "8e2d780d8fd38f81ca9123ee28e4c5a968aaf21e"
MODEL_FILE = "onnx/model.onnx"
MODEL_FILES = (
    MODEL_FILE,
    "config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
)
# Also the default of the EMBEDDING_MODEL_PATH setting. Relative to the working directory.
DEFAULT_MODEL_PATH = Path(".models/jina-embeddings-v2-base-es")


def main() -> None:
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_MODEL_PATH
    snapshot_download(
        MODEL_REPO, revision=MODEL_REVISION, allow_patterns=list(MODEL_FILES), local_dir=target
    )
    print(f"embedding model ready in {target}")


if __name__ == "__main__":
    main()
