# ADR-0001: Record architecture decisions as ADRs

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
The project is designed in conversations and implemented with Claude Code. Without a record, the reasoning behind each decision is lost, and neither people nor the coding agent can look it up later.

## Decision
Every closed architecture decision is stored as a short ADR in `docs/adr/`, numbered and based on `0000-template.md`. Until the first code PR is merged, an accepted ADR may be amended in place, with an `Amended` line under its date. After that an accepted ADR is never edited: if the decision changes, a new ADR supersedes it.

## Alternatives considered
- **Wiki or single document**: goes stale and is not versioned with the code.
- **Nothing, just commits**: the "why" does not fit in a commit message.

## Consequences
- Decisions can be defended in an interview by pointing to the ADR.
- `CLAUDE.md` points to `docs/adr/` so the agent respects the decisions.
