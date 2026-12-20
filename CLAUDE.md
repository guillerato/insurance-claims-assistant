# Insurance Claims Assistant

Motor claims triage agent (100% fictitious data). Vision and glossary: `docs/vision.md`. Decisions: `docs/adr/` (follow them; if something conflicts with an ADR, stop and ask).

## Commands
- Install: `uv sync`
- Tests: `uv run pytest`
- Lint and format: `uv run ruff check . && uv run ruff format --check .`
- Types: `uv run mypy src`
- Run locally: `docker compose up --build` (API at http://localhost:8000/docs)
- Before calling anything done, run all four: ruff, format, mypy and pytest.

## Layout
- `src/claims_assistant/`: `api/` (FastAPI), `domain/` (Pydantic models), `rules/` (rules engine), `agent/` (LangGraph graph), `rag/`, `adapters/` (policy service, storage, notifications, LLM client).
- `rules/coverage.yaml`: coverage rules. `data/`: fictitious policy wording and cases. `evals/`: golden set.
- `mock_services/policy_api/`: simulated policy API (separate HTTP service).

## Project rules
- The verdict comes from the rules engine, never from the LLM. The LLM only extracts, classifies and writes.
- Every justification cites an existing clause ID; otherwise the case goes to human review.
- `domain/` and `rules/` do no I/O (no network, no database) and import nothing but pydantic and yaml; external clients live only in `adapters/`.
- Any external service failure ends in human review with a reason, never in an unhandled exception.
- Tests never call a real LLM or the network: use the doubles in `tests/fakes/`.
- Configuration only through environment variables (`pydantic-settings`); never secrets in code.
- Code, identifiers, docs and commits in English. Domain data (policy wording, statement values, justification for the claims handler) in Spanish; use the glossary for names.
- Strict typing (mypy strict). No `Any` except at boundaries with external libraries.

## Way of working
- Every task starts from an issue. Begin with a plan and wait for my OK before touching code.
- Small changes, one PR per issue. Don't add dependencies without telling me.
