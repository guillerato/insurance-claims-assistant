# ADR-0013: Langfuse Cloud (EU) for traces and evals, golden set in the repository

- **Status**: Accepted
- **Date**: 2026-12-19

## Context
We need to measure accuracy, human review rate and cost, and see what the agent did in each case.

## Decision
- Langfuse Cloud, EU region, free plan, for per-node traces and experiments.
- A golden set of about 20 fictitious claims with expected verdict and clauses, versioned in `evals/`.
- Deterministic checks (verdict, citations) run in pytest without an LLM; evals with a real LLM are a manual job.

## Alternatives considered
- **Self-hosted Langfuse**: v3 needs Postgres, ClickHouse, Redis and S3, too much for the VPS.
- **LangSmith**: more tied to the LangChain ecosystem and not open source; Langfuse could be self-hosted if ever needed.

## Consequences
- Traces contain no real personal data (everything is fictitious).
- If Langfuse is not configured, the app works the same (tracing is optional).
