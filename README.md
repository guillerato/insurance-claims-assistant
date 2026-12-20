# insurance-claims-assistant

[![CI](https://github.com/guillerato/insurance-claims-assistant/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/guillerato/insurance-claims-assistant/actions/workflows/ci.yml)

AI assistant for motor insurance claims triage: FastAPI + LlamaIndex RAG + LangGraph. Coverage rules decide the verdict and cite the policy clause; the LLM only extracts signals and writes the justification.
All data (insurer, policies, customers, claims) is fictitious. See [docs/vision.md](docs/vision.md) and the decisions in [docs/adr/](docs/adr/).

## Run locally

Requires [uv](https://docs.astral.sh/uv/). It installs Python 3.14 if it is missing.

```bash
uv sync
cp .env.example .env        # optional: every setting has a default
uv run uvicorn --factory claims_assistant.api.app:create_app --reload
```

The API is at http://localhost:8000 (`GET /health`, interactive docs at http://localhost:8000/docs).

## Checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests .claude/hooks
uv run pytest
```

Tests marked `integration` need a local Postgres or Qdrant and are skipped when it is not reachable. Override the addresses with `INTEGRATION_POSTGRES_ADDRESS` and `INTEGRATION_QDRANT_ADDRESS` (`host:port`). Run `uv run pytest -m "not integration"` to leave them out entirely.
