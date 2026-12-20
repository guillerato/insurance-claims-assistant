# ADR-0002: Use GitHub Issues as the specification for each feature

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
We want spec-driven development (SDD) without heavy tooling. Each feature is implemented by Claude Code in a fresh session, starting from a reviewed plan.

## Decision
- Each feature is a GitHub Issue with: context, verifiable acceptance criteria, out of scope and related ADRs (template in `.github/ISSUE_TEMPLATE/`).
- Only the LangGraph graph also gets a spec in `docs/specs/`: a short one, written from the issue without an interview.
- Loop per issue: plan → implement → review in a fresh session against the criteria → small PR that closes the issue.

## Alternatives considered
- **Spec Kit or Kiro**: ceremony and extra files that add nothing to a two-week, one-person project.
- **A single global spec**: too large to use as context for one session.

## Consequences
- The issue and PR history tells the project's story in the public repository.
- Acceptance criteria double as the review checklist.
