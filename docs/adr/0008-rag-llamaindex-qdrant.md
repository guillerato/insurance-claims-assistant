# ADR-0008: RAG with LlamaIndex on Qdrant (VPS) or Azure AI Search (Azure)

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
The clause a verdict relies on comes from the rule that decided (ADR-0004). The justification is better when it can also draw on related clauses (definitions, limits, exclusions), so retrieval supplies that context. Policies use specific terms (deductible, glass) where lexical search may help as much as semantic search. We want to switch providers without touching the agent.

## Decision
- Retrieval supplies supporting context for the justification. It never gates the verdict or the citation: if it returns nothing or fails, the justification is written from the rule's clause alone and the step is recorded as degraded.
- LlamaIndex indexes the policy wording by clause (each chunk keeps its clause ID), using the same clause parser as the rules integrity check.
- Phase 1: self-hosted Qdrant container on the VPS with dense search only.
- Hybrid search (dense + BM25) is a phase-2 experiment, adopted only if the evals show that it retrieves better. BM25 must be configured for Spanish: FastEmbed's `Qdrant/bm25` defaults to English stemming and stop words, and LlamaIndex's default sparse function does not set a language.
- On Azure (phase 2): Azure AI Search.
- The store is chosen by configuration through LlamaIndex's vector store abstraction.

## Alternatives considered
- **Retrieval decides the citation**: redundant with the rule's clause, and every retrieval miss would become a false human review.
- **Chroma**: simpler, but no native hybrid search and less production-ready.
- **pgvector**: would reuse Postgres, but hybrid search needs more manual work.
- **Qdrant Cloud (free tier)**: fallback if the VPS falls short.

## Consequences
- The retriever returns chunks with the clause ID. Together with the rule's clause, those IDs are the only ones the justification may mention, which the verifier checks deterministically.
- Retrieval quality is measured in evals: how often the rule's clause is among the top results.
