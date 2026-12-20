# ADR-0007: Anthropic as LLM provider, the right model for each step, cost measured

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
Cost per claim must be low and measurable. An Anthropic API account is already available.

## Decision
- LLM only where code cannot do the job: extracting signals from free text, writing the justification and, in phase 2, verifying it.
- A small model (Haiku) for extraction and classification; a mid-size model (Sonnet) for the justification. Model IDs are set via environment variables.
- Structured output validated with Pydantic.
- The classifier does not report a confidence score: self-reported confidence is uncalibrated. Doubt is expressed through structural signals (ADR-0014).
- Input/output tokens and cost are recorded per node and per claim, and returned in the response.
- Every LLM use sits behind our own interface with a test double: `Classifier` for extraction and classification, `JustificationWriter` for the justification, and the verifier in phase 2. Other models, such as Jev, can be compared in evals through `Classifier`.
- Prompt caching on the fixed parts is a phase-2 optimisation: the cost per claim is small, and a prompt below the model's minimum cacheable length is silently not cached.

## Alternatives considered
- **Azure OpenAI or Bedrock**: possible later thanks to the interface; nothing to gain in the first version.
- **One large model for everything**: more expensive with no quality gain on extraction.

## Consequences
- The README can show average cost per claim and an accuracy-vs-cost chart per model.
- When prompt caching is enabled, the cost per claim must count cache writes and cache reads at their own prices.
