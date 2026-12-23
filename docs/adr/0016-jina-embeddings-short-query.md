# ADR-0016: Spanish Jina embeddings, searched with a short query

- **Status**: Accepted
- **Date**: 2026-12-23
- **Supersedes**: ADR-0009

## Context
ADR-0009 chose `paraphrase-multilingual-MiniLM-L12-v2` without measuring it. When #8 did, none of its 5 test descriptions found the expected clause in the top 3. The search itself was correct. The likely reason is that the model matches sentences that say the same thing, not a story with the clause that covers it.

We compared it with three other models on 13 cases: the 5 test descriptions (Q) and the 8 sample claims. The expected clauses were written down before running anything. Each model was tried with the policyholder's description, with the search limited to the chapters of the claim type plus definitions and general exclusions, with a short query in insurance terms, and with both.

The rule set beforehand: the smallest model that finds all 5 Q cases in the top 3 and stays under 1.5 GB of memory.

## Decision
- **Model**: `jinaai/jina-embeddings-v2-base-es` (768 dimensions, Apache-2.0), at a pinned revision.
- **Query**: a short query in insurance terms, such as "rotura de lunas por impacto de piedra", written by the LLM that reads the description (#9). If it is missing, the description is used. `retrieve` returns the top 5, not filtered by chapter.
- **Embedding class**: our own small LlamaIndex class over FastEmbed. The official `llama-index-embeddings-fastembed` needs Python < 3.13.
- **Unchanged from ADR-0009**: embeddings run in process with FastEmbed (ONNX, CPU), with no API key and no PyTorch. The model is downloaded when the image is built, never at runtime. Phase 1 is dense only. If hybrid search is adopted (#23), its lexical side uses `Qdrant/bm25` configured for Spanish.

## Results
Cells show: Q cases in the top 3 · all 13 in the top 3 · all 13 in the top 5 · mean rank of the 13.

| Model | Description | Chapters | Short query | Short query + chapters |
|---|---|---|---|---|
| MiniLM (ADR-0009) | 0/5 · 1 · 2 · 14.9 | 0/5 · 3 · 5 · 7.8 | 3/5 · 7 · 8 · 3.8 | **5/5** · 11 · 11 · 2.8 |
| **Jina es (chosen)** | 3/5 · 6 · 9 · 5.8 | 4/5 · 10 · 11 · 3.2 | **4/5 · 12 · 13 · 1.8** | 4/5 · 12 · 13 · 1.6 |
| Jina es, int8 | 3/5 · 6 · 6 · 8.1 | 4/5 · 9 · 10 · 3.8 | 3/5 · 9 · 12 · 2.7 | 4/5 · 10 · 12 · 2.3 |
| Qwen3-Embedding-0.6B-Q | 2/5 · 5 · 7 · 6.5 | **5/5** · 11 · 11 · 3.3 | **5/5** · 13 · 13 · 1.3 | **5/5** · 13 · 13 · 1.2 |
| Qwen3-Embedding-0.6B-Q, task instruction | 4/5 · 9 · 9 · 4.5 | **5/5** · 11 · 12 · 2.1 | **5/5** · 12 · 12 · 1.7 | **5/5** · 13 · 13 · 1.2 |
| multilingual-e5-large | 4/5 · 7 · 7 · 7.0 | 4/5 · 8 · 10 · 4.3 | **5/5** · 13 · 13 · 1.4 | **5/5** · 13 · 13 · 1.4 |

The two Qwen rows are the same model with a different instruction before each query: the general one from its authors, and one written for this task.

| Model | Files | Peak memory, indexing and searching | Time per description, 2 threads |
|---|---|---|---|
| MiniLM | 0.25 GB | 0.78 GiB | 6 ms |
| **Jina es** | 0.64 GB | 0.98 GiB | 21 ms |
| Jina es, int8 | 0.16 GB | 0.51 GiB | 10 ms |
| Qwen3-Embedding-0.6B-Q | 1.13 GB | 1.84 GiB | 320 ms |
| multilingual-e5-large | 2.25 GB | 2.05 GiB | 65 ms |

The memory figure is the peak of one process with the API's code and the model loaded, while it indexes the 118 clauses and runs the searches. The API only searches, so for the API it is an upper bound. In a separate run that measured searches alone, the models over the limit were still over it: 1.84 GiB for Qwen and 1.83 GiB for e5-large, against 0.98 GiB for Jina.

Repeat it with `uv run python -m evals.compare_embeddings`. The cases are in `evals/retrieval_cases.json`.

## Why we did not follow our own rule
Read literally, the rule picks MiniLM with the short query and the chapter filter. Jina does not meet it: a rear-end collision finds its clause at rank 4, behind three other own-damage clauses. We chose Jina after seeing the results, for these reasons:

- **MiniLM passes with no margin.** Three of its five Q cases are at exactly rank 3.
- **It misses the simplest theft.** "Robo del vehículo completo" finds the theft clause at rank 6 in both sample claims, which the rule did not count.
- **It depends on the exact words.** With the short query alone, "rotura de lunas por impacto de piedra" gives rank 4 and "rotura de parabrisas por impacto de piedra" gives rank 6.
- **It needs both changes at once.** With Jina the filter adds almost nothing, so the search stays simple.

The price is a looser criterion: the test for #8 now asks for the top 5 instead of the top 3.

## Alternatives considered
- **MiniLM with the short query and the filter**: see above.
- **Qwen3-Embedding-0.6B-Q and multilingual-e5-large**: they find more, but both exceed the memory limit.
- **Jina int8**: a quarter of the size and half the memory, but it finds fewer clauses. It is the fallback if the VPS runs short.
- **Searching with the full description**: no model finds all 5 Q cases that way.

## Consequences
- The short queries were written by hand by someone who knew the policy wording. The LLM's may find less, so #9 repeats this check with its real queries.
- With the description as fallback, only 9 of the 13 cases find their clause in the top 5. FastEmbed also cuts the text at 512 tokens, without an error, so the end of a very long description is ignored.
- 13 cases are few: a difference of one or two means little. For the sample claims, the expected clause is the one for the type of damage, because a description does not reveal the coverage tier or an expired policy.
- Each model has its own Qdrant collection, named after it, so going back to an older image still finds that model's index. The collection of a model no longer used stays until someone deletes it.
- The model adds about 0.4 GB more to the image than the previous one.
