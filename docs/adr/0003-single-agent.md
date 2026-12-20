# ADR-0003: A single LangGraph agent instead of multiple agents

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
Triaging a claim is a sequential flow: extract signals, look up the policy, apply rules, retrieve supporting clauses, write and verify. The steps depend on each other and share the same state.

## Decision
A single LangGraph graph with typed state and specialised nodes. Verification is another node of the same graph.

- Phase 1: a deterministic citation check. The justification must mention the clause of the applied rule and no clause ID other than those given to the writer. If it fails, the case goes to human review.
- Phase 2: an LLM review of the justification with a clean context runs after the deterministic check (generator + verifier pattern). On failure the writer retries once; if it fails again, the case goes to human review.

## Alternatives considered
- **Multiple agents (CrewAI or a LangGraph supervisor)**: more calls, more cost and harder debugging, with no independent work to parallelise.
- **Linear chain without a graph**: cannot express the phase-2 verifier retry or the pause for human review.

## Consequences
- Lower cost and latency per claim, and traces that are easier to read.
- Moving to multiple agents remains an option if independent tasks appear (for example, several lines of business).
