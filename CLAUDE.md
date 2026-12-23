# Insurance Claims Assistant

Motor claims triage agent (100% fictitious data). Vision and glossary: `docs/vision.md`. Decisions: `docs/adr/` (follow them; if something conflicts with an ADR, stop and ask).

## Commands
- Install: `uv sync`
- Tests: `uv run pytest`
- Lint and format: `uv run ruff check . && uv run ruff format --check .`
- Types: `uv run mypy src tests evals .claude/hooks`
- Run locally: `docker compose up --build` (API at http://localhost:8000/docs)
- Before calling anything done, run all four: ruff, format, mypy and pytest.

## Layout
- `src/claims_assistant/`: `api/` (FastAPI and app startup), `domain/` (Pydantic models), `rules/` (rules engine code only, that is `src/claims_assistant/rules/`), `agent/` (LangGraph graph), `rag/` (retrieval, holds the Qdrant client), `adapters/` (policy service, Postgres repository, LLM clients; notifications and document storage arrive in phase 2).
- `rules/` at the repo root: data only (`coverage.yaml`, the coverage rules), no code. `data/`: fictitious policy wording and cases. `evals/`: golden set.
- `mock_services/policy_api/`: simulated policy API (separate HTTP service).

## Project rules
- The verdict comes from the rules engine, never from the LLM. The rules run on the declared claim type, the date of loss and the policy. The LLM extracts signals and writes, and its output can only move a case towards human review.
- Cited clauses come from the applied rule, by clause ID. The justification must mention the rule's clause and no clause ID other than those given to the writer; otherwise the case goes to human review. Retrieval only adds supporting context and never gates the verdict.
- The app does not start if `rules/coverage.yaml` is invalid or cites a clause ID that is missing from the policy wording.
- `domain/` and `rules/` do no I/O (no network, no database, no file access) and import nothing but pydantic (including pydantic_core), yaml and the standard library: their loaders take text, and app startup reads the files. External clients live only in `adapters/` and `rag/`.
- A failure of a required service (policy service, LLM) ends in human review with a reason, never in an unhandled exception. A retrieval failure only degrades the justification to the rule's clause and is recorded in the steps.
- Tests never call a real LLM or the network: use the doubles in `tests/fakes/`. The only exception is tests marked `integration`, which use a local Postgres or Qdrant container or the embedding model already on disk. They are skipped when it is missing, except in CI, where `INTEGRATION_REQUIRED` makes them fail.
- Configuration only through environment variables (`pydantic-settings`); never secrets in code.
- Code, identifiers, enum values (claim type, coverage tier, verdict, status, review reason), docs and commits in English. Free-text domain data (policy wording, policyholder description, free-text statement fields, justification for the claims handler) in Spanish; use the glossary for names.
- Strict typing (mypy strict). No `Any` except at boundaries with external libraries.
- For `src/claims_assistant/domain/` and `src/claims_assistant/rules/`, write the failing test first and run it to see it fail before writing the code.

## Way of working
- Every task starts from an issue. Begin with a plan and wait for my OK before touching code.
- Read issues with `gh issue view N --json title,body,comments`: comments add acceptance criteria.
- Small changes, one PR per issue. Don't add dependencies without telling me.
- Only the LangGraph graph gets a spec in `docs/specs/`: a short one, written from the issue without an interview.
- Branches for issues are named `<type>/<number>-<slug>` (e.g. `feat/6-rules-engine`).
- Before shipping, run the `reviewer` agent on the issue.
- Never commit or push unless I ask; `/ship-issue [issue]` is that request.
- The Stop hook runs ruff, format and mypy, not pytest: stopping with failing tests for my review is fine.
