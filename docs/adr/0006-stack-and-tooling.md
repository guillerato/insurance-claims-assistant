# ADR-0006: Python 3.14 with uv, ruff, mypy, pytest and Docker from the first commit

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
We want visible quality from day one and a reproducible environment locally (WSL), in CI and in deployment.

## Decision
- Python 3.14 pinned with `uv python pin`; dependencies in `pyproject.toml` and `uv.lock`.
- FastAPI for the API, LangGraph for the agent and LlamaIndex for RAG.
- ruff (lint and format), mypy in strict mode and pytest. GitHub Actions CI runs all four on every push and PR.
- Tests never call a real LLM; they use test doubles. Evals with a real LLM are run by hand: locally in phase 1, as a manual workflow in phase 2.
- Multi-stage Docker image from the first issue; `docker compose` starts the app and its dependencies.

## Alternatives considered
- **Poetry or pip-tools**: slower and more configuration than uv.
- **Python 3.13 as a fallback**: not needed. On 2026-12-20 the full planned dependency set (FastAPI, LangGraph, LlamaIndex, FastEmbed with onnxruntime, the Qdrant client, SQLAlchemy, Alembic, psycopg, the Anthropic SDK and Langfuse) resolved with binary wheels on Python 3.14.

## Consequences
- CI is green from the first PR and every issue keeps it green.
- Python 3.14 is fixed: there is no fallback version.
