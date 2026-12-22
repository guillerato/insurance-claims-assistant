# insurance-claims-assistant

[![CI](https://github.com/guillerato/insurance-claims-assistant/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/guillerato/insurance-claims-assistant/actions/workflows/ci.yml)

AI assistant for motor insurance claims triage: FastAPI + LlamaIndex RAG + LangGraph. Coverage rules decide the verdict and cite the policy clause; the LLM only extracts signals and writes the justification.
All data (insurer, policies, customers, claims) is fictitious. See [docs/vision.md](docs/vision.md) and the decisions in [docs/adr/](docs/adr/).

## Demo

https://claims.guillerato.dev: for now only `GET /health` and the interactive docs at https://claims.guillerato.dev/docs. Claims triage arrives with the next issues.

## Run locally

Requires [uv](https://docs.astral.sh/uv/). It installs Python 3.14 if it is missing.

```bash
uv sync
cp .env.example .env        # optional: every setting has a default
uv run uvicorn --factory claims_assistant.api.app:create_app --reload
```

The API is at http://localhost:8000 (`GET /health`, interactive docs at http://localhost:8000/docs).

### With Docker

```bash
docker compose up --build
```

This starts the API (same image as in deployment), Postgres and Qdrant, with data in named volumes. The API reads `.env` if it exists. Postgres (`127.0.0.1:5432`, database `claims`, user and password `postgres`) and Qdrant (`127.0.0.1:6333` and `6334`) listen on localhost only. Override `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` or `POSTGRES_HOST_PORT` in the shell or in `.env`; they configure the containers, not the app. `docker compose down --volumes` also deletes the data.

## Checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests .claude/hooks
uv run pytest
```

Tests marked `integration` need a local Postgres or Qdrant and are skipped when it is not reachable. Override the addresses with `INTEGRATION_POSTGRES_ADDRESS` and `INTEGRATION_QDRANT_ADDRESS` (`host:port`). Run `uv run pytest -m "not integration"` to leave them out entirely.

## Deployment

The demo runs on a VPS with [Dokploy](https://dokploy.com/), which provides the environment variables and HTTPS (Traefik with Let's Encrypt). See [ADR-0012](docs/adr/0012-deployment.md).

- **On merge to `main`**: after `checks` and `docker` pass, the CI `publish` job pushes `ghcr.io/guillerato/insurance-claims-assistant` tagged `latest` and `sha-<short>`. It then calls the Dokploy API (`compose.deploy`), and Dokploy pulls the image and restarts the stack. No manual step is needed. To redeploy by hand, re-run the `publish` job or click Deploy in Dokploy.
- **Stack**: one Dokploy Compose service from [deploy/compose.prod.yml](deploy/compose.prod.yml) with `api`, `claims-postgres` and `claims-qdrant`. The file's header lists the Dokploy settings it relies on: Auto Deploy off, the domain on `api` (port 8000), and the dependencies detached from the shared `dokploy-network`.
- **Secrets**: none in the repo. The app and container settings (`POSTGRES_PASSWORD`, …) live in the Dokploy Environment tab. The deploy credentials (`DOKPLOY_URL`, `DOKPLOY_API_KEY`, `DOKPLOY_COMPOSE_ID`) are secrets of the GitHub `production` environment, which is limited to `main`.
- **Rollback**: set `API_IMAGE_TAG` to an earlier `sha-<short>` tag in Dokploy and deploy. While it is set, merges still publish but the VPS keeps running the pinned image; remove it and deploy to go back to `latest`.
