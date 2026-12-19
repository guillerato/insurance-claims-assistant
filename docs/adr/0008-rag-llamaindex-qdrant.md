# ADR-0008: RAG with LlamaIndex on Qdrant (VPS) or Azure AI Search (Azure)

- **Status**: Accepted
- **Date**: 2026-12-19

## Context
The justification must cite exact policy wording clauses. Policies use specific terms (deductible, glass) where lexical search helps as much as semantic search. We want to switch providers without touching the agent.

## Decision
- LlamaIndex chunks the policy wording by clause (each chunk keeps its clause ID) and indexes it.
- On the VPS: self-hosted Qdrant container with hybrid search (dense + BM25).
- On Azure: Azure AI Search.
- The store is chosen by configuration through LlamaIndex's vector store abstraction.

## Alternatives considered
- **Chroma**: simpler, but no native hybrid search and less production-ready.
- **pgvector**: would reuse Postgres, but hybrid search needs more manual work.
- **Qdrant Cloud (free tier)**: fallback if the VPS falls short.

## Consequences
- The retriever returns chunks with the clause ID, which the verifier checks deterministically.
- Retrieval quality is measured in evals.
