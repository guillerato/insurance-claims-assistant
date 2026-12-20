# ADR-0007: Anthropic as LLM provider, the right model for each step, cost measured

- **Status**: Accepted
- **Date**: 2026-12-19

## Context
Cost per claim must be low and measurable. An Anthropic API account is already available.

## Decision
- LLM only where code cannot do the job: extracting and classifying from free text, writing the justification and verifying it.
- A small model (Haiku) for extraction and classification; a mid-size model (Sonnet) for the justification. Model IDs are set via environment variables.
- Structured output validated with Pydantic, and prompt caching on the fixed parts.
- Input/output tokens and cost are recorded per node and per claim, and returned in the response.
- The LLM sits behind our own interface (`Classifier` for classification) so other models, such as Jev, can be compared in evals.

## Alternatives considered
- **Azure OpenAI or Bedrock**: possible later thanks to the interface; nothing to gain in the first version.
- **One large model for everything**: more expensive with no quality gain on extraction.

## Consequences
- The README can show average cost per claim and an accuracy-vs-cost chart per model.
