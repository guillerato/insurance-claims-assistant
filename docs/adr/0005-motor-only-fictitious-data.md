# ADR-0005: Motor insurance only, 100% fictitious data, Spanish domain data

- **Status**: Accepted
- **Date**: 2026-12-19

## Context
There are about two weeks of work and no domain expertise to start from. The repository is public and the target user is a Spanish insurer.

## Decision
- Motor line only: third-party, extended third-party and comprehensive tiers (with or without deductible).
- Four claim types: two-vehicle collision with accident statement, glass breakage, theft and hail.
- Insurer, policies, customers, claims and policy wording are fictitious, inspired by the usual Spanish structure without copying real texts.
- The accident statement arrives as structured JSON.
- Language: code, docs, issues and commits in English; domain data (policy wording, statement values, the justification shown to the claims handler) in Spanish. The glossary in `docs/vision.md` maps the terms.

## Alternatives considered
- **Several lines (home, health)**: multiplies rules and data without adding anything to the architecture.
- **Real or scanned documents**: licensing and privacy issues, and would require OCR.
- **Everything in Spanish**: less useful as a public portfolio.

## Consequences
- Business assumptions are documented in `docs/vision.md`.
- Other lines appear in the README as an extension.
