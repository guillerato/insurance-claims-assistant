# ADR-0015: Public demo with precomputed examples and live mode behind an access code

- **Status**: Accepted
- **Date**: 2026-12-19

## Context
The demo is public, but every live claim costs money in LLM calls.

## Decision
- Precomputed examples (covered, not covered, human review and a prompt-injection attempt) replayed without calling the LLM, including their steps.
- Live mode protected by an access code in a header, with rate limiting and a spend cap on the Anthropic workspace.
- Shut down after the hiring process; the repository stays public.

## Alternatives considered
- **Open demo without protection**: cost and abuse risk.
- **Video only**: cannot be tried out.

## Consequences
- The UI (React with Vite, Tailwind and shadcn/ui, live steps over SSE) comes after the backend works; Swagger is the fallback.
