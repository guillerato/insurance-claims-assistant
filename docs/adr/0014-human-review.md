# ADR-0014: Human review with graph pause, ntfy notification and structural triggers

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
When in doubt, a person decides. The claims handler must find out and be able to decide from their phone, and the case is not closed until they do.

## Decision
- A case goes to review when any of the reasons in `docs/vision.md` applies (missing field, contradiction, possible exclusion, claim type mismatch, no rule applies, failed citation check or required service down). The reason is always stored.
- Triggers are structural, not a confidence threshold: the classified claim type differs from the declared one, or the classifier flags a contradiction or a possible exclusion.
- The result has a `status` (`pending_review` or `closed`), a `verdict` and `decided_by` (`rules` or `claims_handler`). A case sent to review stays `pending_review` with verdict `human_review`. The handler's decision sets the verdict to covered or not covered, `decided_by` to `claims_handler` and the status to `closed`. The review reason is kept, so the human review rate stays measurable.
- The graph pauses with LangGraph's `interrupt()` and resumes through a decision endpoint (state stored in Postgres, ADR-0010).
- Notification through ntfy: a push with a button that opens the review screen; approval goes through the API with the access code.
- The claims handler's corrections are stored to grow the golden set.

## Alternatives considered
- **Confidence threshold (for example, below 0.8)**: self-reported LLM confidence is uncalibrated, and about 20 golden cases cannot tune a cutoff.
- **ntfy buttons that approve directly**: faster, but bypasses authentication and the screen with the case context.
- **Telegram bot**: more integration work for the same result.
- **Email**: slower and worse for a demo.

## Consequences
- First version: a `human_review` verdict with a reason and status `pending_review`. Pause, notification and resume come in phase 2.
