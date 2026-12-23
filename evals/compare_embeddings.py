"""Compare embedding models on the retrieval cases: `uv run python -m evals.compare_embeddings`.

Measures how often each model finds the expected clause, with four ways of searching, and what it
costs in time and memory. ADR-0016 has the results that chose the current model.

- `description`: the policyholder's own words.
- `chapters`: the same, only in the chapters of the claim type, definitions and general exclusions.
- `short`: a short query in insurance terms.
- `short + chapters`: both.

Name some models to run only those. The first run downloads about 4.4 GB to `.models/compare`, which
can be deleted afterwards. Models run one at a time, each in its own process, so that memory and
times are not mixed. Vectors are compared directly, without Qdrant: the ranking is the same.

`retrieval_cases.json` holds the 13 cases. The expected clauses were fixed before any model ran; do
not adjust them to a result.
"""

import json
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding
from fastembed.common.model_description import ModelSource, PoolingType
from huggingface_hub import snapshot_download

# Imported for their memory: the peak includes the API's code, the model, indexing every clause and
# the searches. The API itself only searches, so for the API it is an upper bound.
import claims_assistant.api.app
import claims_assistant.rag.retriever  # noqa: F401
from claims_assistant.config import Settings
from claims_assistant.domain import Clause, parse_policy_wording

CASES_PATH = Path(__file__).with_name("retrieval_cases.json")
MODELS_DIR = Path(".models/compare")
THREADS = 2  # closer to a small VPS than every core of a workstation
TOKENIZER_FILES = (
    "config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
)

CHAPTERS = {"collision": "3", "glass": "4", "theft": "5", "hail": "6"}
COMMON_CHAPTERS = {"1", "11"}  # definitions and general exclusions

QWEN_REPO = "Qdrant/Qwen3-Embedding-0.6B-onnx"
QWEN_REVISION = "af95f2c416ffe9379369ad64f9113e865db6112c"
JINA_REPO = "jinaai/jina-embeddings-v2-base-es"
JINA_REVISION = "8e2d780d8fd38f81ca9123ee28e4c5a968aaf21e"


@dataclass(frozen=True)
class Model:
    """A model and the prefixes its authors ask for. FastEmbed does not add them."""

    fastembed_name: str
    repo: str
    revision: str
    files: tuple[str, ...]
    query_prefix: str = ""
    document_prefix: str = ""


MODELS = {
    "minilm": Model(
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        "Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q",
        "faf4aa4225822f3bc6376869cb1164e8e3feedd0",
        ("model_optimized.onnx",),
    ),
    "jina-es": Model(JINA_REPO, JINA_REPO, JINA_REVISION, ("onnx/model.onnx",)),
    "jina-es-int8": Model(
        "local/jina-es-int8", JINA_REPO, JINA_REVISION, ("onnx/model_quantized.onnx",)
    ),
    "qwen3-0.6b-q": Model(
        "Qwen/Qwen3-Embedding-0.6B-Q",
        QWEN_REPO,
        QWEN_REVISION,
        ("onnx/model_quantized.onnx",),
        query_prefix="Instruct: Given a web search query, retrieve relevant passages that answer "
        "the query\nQuery:",
    ),
    "qwen3-0.6b-q-task": Model(
        "Qwen/Qwen3-Embedding-0.6B-Q",
        QWEN_REPO,
        QWEN_REVISION,
        ("onnx/model_quantized.onnx",),
        query_prefix="Instruct: Given a car insurance claim described by the policyholder, "
        "retrieve the policy clauses that apply to it\nQuery:",
    ),
    "e5-large": Model(
        "intfloat/multilingual-e5-large",
        "Qdrant/multilingual-e5-large-onnx",
        "ac6781cd1cf88b8306a536d7c9d18a5bd57cc14b",
        ("model.onnx", "model.onnx_data"),
        query_prefix="query: ",
        document_prefix="passage: ",
    ),
}


def download(model: Model) -> Path:
    folder = MODELS_DIR / model.repo.replace("/", "--")
    if not all((folder / name).is_file() for name in (*model.files, *TOKENIZER_FILES)):
        snapshot_download(
            model.repo,
            revision=model.revision,
            allow_patterns=[*model.files, *TOKENIZER_FILES],
            local_dir=folder,
        )
    return folder


def peak_memory_gib() -> float:
    """Peak memory of this process. Linux only, like the Docker image."""
    status = Path("/proc/self/status").read_text(encoding="ascii")
    line = next(line for line in status.splitlines() if line.startswith("VmHWM"))
    return int(line.split()[1]) / 1024**2


def rank(expected: str, scores: np.ndarray, clauses: list[Clause], chapters: set[str]) -> int:
    """Position of the expected clause among those of the given chapters (all of them if empty)."""
    kept = {
        clause.clause_id: score
        for clause, score in zip(clauses, scores, strict=True)
        if not chapters or clause.clause_id.split(".")[0] in chapters
    }
    return 1 + sum(bool(score > kept[expected]) for score in kept.values())


def measure(name: str) -> None:
    """Print the rows of one model. Runs in a process of its own."""
    model = MODELS[name]
    if name == "jina-es-int8":  # FastEmbed only knows the full-size file
        TextEmbedding.add_custom_model(
            model.fastembed_name,
            pooling=PoolingType.MEAN,
            normalization=True,
            sources=ModelSource(hf=model.repo),
            dim=768,
            model_file=model.files[0],
        )
    folder = str(download(model))
    embedder = TextEmbedding(
        model.fastembed_name,
        cache_dir=folder,
        specific_model_path=folder,
        cuda=False,
        threads=THREADS,
    )

    def embed(texts: list[str]) -> np.ndarray:
        vectors = np.array(list(embedder.embed(texts, batch_size=10)), dtype=np.float64)
        return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    wording = Settings(_env_file=None).policy_wording_path.read_text(encoding="utf-8")
    clauses = parse_policy_wording(wording)
    documents = embed([f"{model.document_prefix}{c.title}\n\n{c.text}" for c in clauses])

    embed([model.query_prefix + cases[0]["description"]])  # the first query is not representative
    times: list[float] = []
    rows: list[str] = []
    for text_key, by_chapter, label in (
        ("description", False, "description"),
        ("description", True, "chapters"),
        ("short", False, "short"),
        ("short", True, "short + chapters"),
    ):
        ranks: dict[str, int] = {}
        for case in cases:
            started = time.perf_counter()
            vector = embed([model.query_prefix + case[text_key]])[0]
            if text_key == "description":
                times.append(1000 * (time.perf_counter() - started))
            chapters = {CHAPTERS[case["type"]], *COMMON_CHAPTERS} if by_chapter else set()
            ranks[case["id"]] = rank(case["expected"], documents @ vector, clauses, chapters)
        every = list(ranks.values())
        written = [position for case_id, position in ranks.items() if case_id.startswith("Q")]
        top_3, top_5 = sum(r <= 3 for r in every), sum(r <= 5 for r in every)
        rows.append(
            f"| {name} | {label} | {sum(r <= 3 for r in written)}/{len(written)} "
            f"| {top_3}/{len(every)} | {top_5}/{len(every)} "
            f"| {statistics.mean(every):.1f} | {' '.join(f'{k}:{r}' for k, r in ranks.items())} |"
        )
    print("\n".join(rows))
    print(
        f"{name}: {statistics.median(times):.0f} ms per description with {THREADS} threads, "
        f"{peak_memory_gib():.2f} GiB at most",
        file=sys.stderr,
    )


def main() -> int:
    names = sys.argv[1:] or list(MODELS)
    if unknown := set(names) - MODELS.keys():
        print(f"unknown models {sorted(unknown)}; choose from {list(MODELS)}", file=sys.stderr)
        return 2
    print("| Model | Search | Q in top 3 | All in top 3 | All in top 5 | Mean rank | Ranks |")
    print("|---|---|---|---|---|---|---|", flush=True)
    for name in names:
        code = f"from evals.compare_embeddings import measure; measure({name!r})"
        subprocess.run([sys.executable, "-c", code], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
