# Insurance Claims Assistant

[![CI](https://github.com/guillerato/insurance-claims-assistant/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/guillerato/insurance-claims-assistant/actions/workflows/ci.yml)

This project is building an assistant for claims handlers, the people at a car insurer who decide whether a claim is covered. For each claim, it will suggest an answer (covered, not covered, or "a person should look at this") and show the policy clause behind it.

**All data is fictitious.** The insurer, policies, customers and claims are invented. The project is still being built, and [What works today](#what-works-today) shows how far it has got.

**Tech stack:** Python, FastAPI, Pydantic, RAG (with LlamaIndex and Qdrant), Anthropic's Claude models, Docker and GitHub Actions today. Planned: LangGraph, Postgres and Azure deployment.

## An example

- **The claim:** a stone thrown up by a lorry cracks a customer's windscreen on the motorway. Their policy is "extended third-party", the middle of three levels of cover, and it was valid that day.
- **The verdict:** covered.
- **The clause behind it:** 4.1.1, "Rotura de lunas" (broken glass). It says the insurer pays to repair or replace the car's glass when it breaks for reasons such as a stone impact.

The same broken windscreen on a basic "third-party" policy is not covered, because clause 2.2.2 leaves glass out. The policy text is in Spanish because the invented insurer is Spanish.

## How it decides

1. **The AI reads and explains.** A language model (LLM) will read the customer's description, look for warning signs, and write the explanation for the claims handler. The first part is built but not connected yet; writing the explanation is planned.
2. **The rules decide.** Fixed, written rules compare the type of claim, the date and the policy, and each rule names its clause. The AI can never approve or reject a claim. This step works today.
3. **A person reviews the doubtful cases.** If the description contradicts the claim, or suggests something like alcohol, the rules give no answer and mark the case for a person. That check works today. The AI that spots those signs is not connected to it yet, and the screen where a person will decide is planned.

## What works today

**Working:**
- The rules, for four types of claim (collision, broken glass, theft and hail) and three levels of cover.
- An invented policy document, plus sample customer policies and claims.
- A simulated policy system, as a separate service, and the client that will look up policies in it. If that system is down, the client gives up after 10.5 seconds at most, so the claim can go to a person.
- A search that finds the policy clauses related to a claim. With the short search phrases that the AI writes, the right clause is among the first 5 results in 12 of 13 test cases. With the customer's own words it is 9 of 13. The search is not connected to the claim flow yet.
- The AI step that reads the description: it looks for warning signs and for contradictions with the rest of the claim, and writes a short search phrase. If it fails, it gives up after 30 seconds at most, so the claim can go to a person. It has been tried with the real model on a few test claims, for about 0.0004 US dollars each. In the last run, 29 of the 30 answers on the warning-sign cases were as expected, and the claim in the other one still goes to a person. These are too few cases to say how accurate it is ([results](evals/README.md#results)). It is not connected to the claim flow yet.
- The AI step that writes the explanation for the claims handler, and an automatic check that it names the policy clause behind the decision and no clause it was not given. This step never sees the customer's own words, so instructions hidden there cannot reach it. It has been tried once with the real model, on seven test claims, for about 0.006 US dollars each. All seven texts passed the automatic check, and a person read them and found them correct. These are too few cases to measure quality ([results](evals/README.md#writer-with-the-real-model)). It is not connected to the claim flow yet.
- A safety check: the service does not start if a rule points to a clause that does not exist.
- The service is online and updates automatically when the main version of the code changes, but it does not accept claims yet.

**Planned:**
- First: connecting the AI steps, sending in a claim and getting an answer, accuracy and cost measurements, and a demo with ready-made examples.
- Later: a web page for claims handlers, and approving doubtful cases from a phone.

The full plan is in the [product vision](docs/vision.md), and the reasons behind each technical choice are in the [decision records](docs/adr/).

## Demo

https://claims.guillerato.dev/docs is a technical page that shows the service is running. You cannot try a claim there yet.

## Run locally

Requires [uv](https://docs.astral.sh/uv/). It installs Python 3.14 if it is missing.

```bash
uv sync
cp .env.example .env        # optional: every setting has a default
uv run uvicorn --factory claims_assistant.api.app:create_app --reload
```

The API is at http://localhost:8000 (`GET /health`, interactive docs at http://localhost:8000/docs).

The simulated policy API is a separate service. Run it in another terminal:

```bash
uv run uvicorn --factory mock_services.policy_api.app:create_app --port 8001
```

To see how failures are handled, turn on its [failure mode](mock_services/policy_api/README.md#failure-mode).

The policy search needs its model (about 640 MB, downloaded once), Qdrant and the policy text loaded into it:

```bash
uv run python -m claims_assistant.rag.download_model
docker compose up -d qdrant
uv run python -m claims_assistant.rag.ingest
```

The last command prints `118 clauses indexed, 0 deleted`. Run it again whenever the policy text changes.

The AI step needs an [Anthropic API key](https://platform.claude.com/docs/en/manage-claude/api-keys) in `.env`, as `ANTHROPIC_API_KEY`. The service and the tests work without it. Trying it with the real model costs money: see [evals](evals/README.md).

### With Docker

```bash
docker compose up --build
```

This starts the API (same image as in deployment), the simulated policy API (`127.0.0.1:8001`), Postgres and Qdrant, with data in named volumes. It also loads the policy text into Qdrant: the `ingest` service does that and exits. The image already includes the search model. The API reads `.env` if it exists. Postgres (`127.0.0.1:5432`, database `claims`, user and password `postgres`) and Qdrant (`127.0.0.1:6333` and `6334`) listen on localhost only. Override `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` or `POSTGRES_HOST_PORT` in the shell or in `.env`; they configure the containers, not the app. `docker compose down --volumes` also deletes the data.

## Checks

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests evals .claude/hooks
uv run pytest
```

Tests marked `integration` need a local Postgres or Qdrant, or the search model, and are skipped when it is missing. In CI, `INTEGRATION_REQUIRED=qdrant,model` makes them fail instead. Override the addresses with `INTEGRATION_POSTGRES_ADDRESS` and `INTEGRATION_QDRANT_ADDRESS` (`host:port`). Run `uv run pytest -m "not integration"` to leave them out entirely.

## Deployment

The demo runs on a VPS with [Dokploy](https://dokploy.com/), which provides the environment variables and HTTPS (Traefik with Let's Encrypt). See [ADR-0012](docs/adr/0012-deployment.md).

- **On merge to `main`**: after `checks` and `docker` pass, the CI `publish` job pushes `ghcr.io/guillerato/insurance-claims-assistant` tagged `latest` and `sha-<short>`. It then calls the Dokploy API (`compose.deploy`), and Dokploy pulls the image and restarts the stack. No manual step is needed. To redeploy by hand, re-run the `publish` job or click Deploy in Dokploy.
- **Stack**: one Dokploy Compose service from [deploy/compose.prod.yml](deploy/compose.prod.yml) with `api`, `claims-postgres`, `claims-qdrant` and `claims-ingest`, which loads the policy text into Qdrant on every deploy and exits. The file's header lists the Dokploy settings it relies on: Auto Deploy off, the domain on `api` (port 8000), and the dependencies detached from the shared `dokploy-network`.
- **Secrets**: none in the repo. The app and container settings (`POSTGRES_PASSWORD`, …) live in the Dokploy Environment tab. The deploy credentials (`DOKPLOY_URL`, `DOKPLOY_API_KEY`, `DOKPLOY_COMPOSE_ID`) are secrets of the GitHub `production` environment, which is limited to `main`.
- **Rollback**: set `API_IMAGE_TAG` to an earlier `sha-<short>` tag in Dokploy and deploy. While it is set, merges still publish but the VPS keeps running the pinned image; remove it and deploy to go back to `latest`.
