# ADR-0005: Motor insurance only, 100% fictitious data, Spanish domain data

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
There are about two weeks of work and no domain expertise to start from. The repository is public and the target user is a Spanish insurer.

## Decision
- Motor line only: third-party, extended third-party and comprehensive tiers (with or without deductible).
- Four claim types: two-vehicle collision with accident statement, glass breakage, theft and hail.
- A collision claim is the insured's claim for damage to their own vehicle. Fault, third-party liability and recovery from the other insurer are out of scope.
- Insurer, policies, customers, claims and policy wording are fictitious, inspired by the usual Spanish structure without copying real texts.
- Every claim carries a structured notification (policy ID, date of loss, declared claim type) and a free-text description. The accident statement arrives as structured JSON and is required only for collisions.
- Language: code, docs, issues and commits in English, including enum values (claim type, coverage tier, verdict, status, review reason). Free-text domain data (policy wording, policyholder description, free-text statement fields, the justification shown to the claims handler) in Spanish. The glossary in `docs/vision.md` maps the terms.

## Alternatives considered
- **Several lines (home, health)**: multiplies rules and data without adding anything to the architecture.
- **Real or scanned documents**: licensing and privacy issues, and would require OCR.
- **Everything in Spanish**: less useful as a public portfolio.
- **Deciding fault from the accident statement**: needs domain rules we cannot validate without an expert.

## Consequences
- Business assumptions are documented in `docs/vision.md`.
- Other lines appear in the README as an extension.
- Phase 1 has a single fictitious insurer. Several insurers, each with its own policy wording and rules, are a phase-2 extension.
