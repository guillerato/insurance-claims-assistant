# ADR-0004: YAML rules decide the verdict, not the AI model

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
An insurer needs auditable, repeatable decisions. An LLM can be wrong or be manipulated through the policyholder's description. If the rules ran only on facts the LLM extracted, the LLM would still decide the verdict indirectly.

## Decision
- The LLM only extracts signals from the description (the claim type it describes, signs of exclusions, contradictions) and writes the justification.
- The verdict (covered, not covered or human review) is computed by a Python engine from rules declared in `rules/coverage.yaml`. The rule is chosen from the declared claim type, the date of loss and the policy.
- The LLM's signals can only move a case towards human review: a classified type that differs from the declared one, a contradiction or a possible exclusion sends the case to review. No LLM output can turn a case into covered or not covered.
- Every rule names the policy wording clause that backs it. That clause is the citation: the engine returns it, and its text is looked up by clause ID, not found by search.
- The YAML is validated at startup with Pydantic models and against the policy wording; if it is invalid or cites a clause ID that is missing from the wording, the application does not start.

## Alternatives considered
- **Rules in Python code**: simpler, but mixes business data with logic and does not show the "rules as data" idea.
- **External rules engine (Drools, DMN)**: overkill for the scope.
- **LLM verdict**: not auditable and vulnerable to prompt injection.
- **Rules on LLM-extracted facts only**: the claim type would come from untrusted free text for every claim without an accident statement.

## Consequences
- Rules are tested with table-driven tests, without an LLM.
- A test checks the invariant: whatever the LLM returns, the outcome is either the outcome for the declared facts or human review.
- A prompt injection can at most hide a signal (for example, an exclusion). The evals include a case that tries.
- Editing rules without a deployment is a future extension.
