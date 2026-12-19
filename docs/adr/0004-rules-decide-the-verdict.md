# ADR-0004: YAML rules decide the verdict, not the AI model

- **Status**: Accepted
- **Date**: 2026-12-19

## Context
An insurer needs auditable, repeatable decisions. An LLM can be wrong or be manipulated through the policyholder's description.

## Decision
- The LLM only extracts data and writes the justification.
- The verdict (covered, not covered or human review) is computed by a Python engine from rules declared in `rules/coverage.yaml`.
- The YAML is validated at startup with Pydantic models; if it is invalid, the application does not start.
- Every rule names the policy wording clause that backs it.

## Alternatives considered
- **Rules in Python code**: simpler, but mixes business data with logic and does not show the "rules as data" idea.
- **External rules engine (Drools, DMN)**: overkill for the scope.
- **LLM verdict**: not auditable and vulnerable to prompt injection.

## Consequences
- Rules are tested with table-driven tests, without an LLM.
- Editing rules without a deployment is a future extension.
