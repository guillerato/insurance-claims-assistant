# ADR-0014: Human review with graph pause, ntfy notification and eval-tuned thresholds

- **Status**: Accepted
- **Date**: 2026-12-19

## Context
When in doubt, a person decides. The claims handler must find out and be able to decide from their phone, and the case is not closed until they do.

## Decision
- A case goes to review when any of the reasons in `docs/vision.md` applies (missing field, contradiction, possible exclusion, low confidence, no clause found or service down). The reason is always stored.
- The graph pauses with LangGraph's `interrupt()` and resumes through a decision endpoint (state stored in Postgres, ADR-0010).
- Notification through ntfy: a push with a button that opens the review screen; approval goes through the API with the access code.
- Thresholds (for example, confidence below 0.8) are configuration, not code, and are tuned with the golden set. Every adjustment is recorded here.
- The claims handler's corrections are stored to grow the golden set.

## Alternatives considered
- **ntfy buttons that approve directly**: faster, but bypasses authentication and the screen with the case context.
- **Telegram bot**: more integration work for the same result.
- **Email**: slower and worse for a demo.

## Consequences
- First version: only a "human review" verdict with a reason. Pause, notification and resume come in phase 2.
