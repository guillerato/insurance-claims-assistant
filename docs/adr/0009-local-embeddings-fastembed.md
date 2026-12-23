# ADR-0009: Local embeddings with FastEmbed and a multilingual model

- **Status**: Superseded by ADR-0016
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
Policy wording and descriptions are in Spanish. We want zero cost per embedding, no extra API key and a lightweight Docker image (no PyTorch).

## Decision
FastEmbed (ONNX, CPU, in-process) with `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dimensions, Apache-2.0). Phase 1 uses dense search only. If the phase-2 hybrid search experiment is adopted (ADR-0008), its lexical side uses `Qdrant/bm25`, also through FastEmbed, configured for Spanish.

## Alternatives considered
- **`intfloat/multilingual-e5-large`** (1024 dimensions): likely better quality but heavier. Fallback if evals show poor retrieval.
- **Embeddings API (OpenAI, Voyage, Azure OpenAI)**: another key, another cost and another network dependency.
- **sentence-transformers with PyTorch**: much larger image.

## Consequences
- The model is downloaded at image build time so startup does not depend on the network.
- On Azure we can keep FastEmbed or switch to Azure OpenAI; decided when deploying there.
