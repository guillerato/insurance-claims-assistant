# ADR-0003: A single LangGraph agent instead of multiple agents

- **Status**: Accepted
- **Date**: 2026-12-19

## Context
Triaging a claim is a sequential flow: extract data, look up the policy, retrieve clauses, apply rules, write and verify. The steps depend on each other and share the same state.

## Decision
A single LangGraph graph with typed state and specialised nodes. Verification is another node of the same graph (generator + verifier pattern): first a deterministic citation check, then an LLM review of the justification with a clean context. On failure it retries once; if it fails again, the case goes to human review.

## Alternatives considered
- **Multiple agents (CrewAI or a LangGraph supervisor)**: more calls, more cost and harder debugging, with no independent work to parallelise.
- **Linear chain without a graph**: cannot express the verifier retry or pause for human review.

## Consequences
- Lower cost and latency per claim, and traces that are easier to read.
- Moving to multiple agents remains an option if independent tasks appear (for example, several lines of business).
