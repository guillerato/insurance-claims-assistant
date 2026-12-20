# ADR-0013: Langfuse Cloud (EU) for traces and evals, golden set in the repository

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
We need to measure accuracy, human review rate and cost, and see what the agent did in each case. When a verdict is wrong, we need to know whether extraction, the rules or retrieval caused it.

## Decision
- Langfuse Cloud, EU region, free plan, for per-node traces and experiments (phase 2).
- A golden set of about 20 fictitious claims with expected facts (the classifier's output), expected verdict, expected clauses and review reason, versioned in `evals/`.
- Deterministic checks (verdict, citations) run in pytest without an LLM: each golden case goes through the rules with a fake classifier that returns the expected facts.
- Evals with a real LLM are run by hand: locally in phase 1, as a manual workflow in phase 2. They report verdict accuracy, clause accuracy, extraction accuracy against the expected facts, retrieval quality (the rule's clause among the top results), human review rate and cost.

## Alternatives considered
- **Self-hosted Langfuse**: v3 needs Postgres, ClickHouse, Redis and S3, too much for the VPS.
- **LangSmith**: more tied to the LangChain ecosystem and not open source; Langfuse could be self-hosted if ever needed.

## Consequences
- Traces contain no real personal data (everything is fictitious).
- If Langfuse is not configured, the app works the same (tracing is optional).
