# ADR-0006: Python 3.14 with uv, ruff, mypy, pytest and Docker from the first commit

- **Status**: Accepted
- **Date**: 2026-12-19

## Context
We want visible quality from day one and a reproducible environment locally (WSL), in CI and in deployment.

## Decision
- Python 3.14 pinned with `uv python pin`; dependencies in `pyproject.toml` and `uv.lock`.
- FastAPI for the API, LangGraph for the agent and LlamaIndex for RAG.
- ruff (lint and format), mypy in strict mode and pytest. GitHub Actions CI runs all four on every push and PR.
- Tests never call a real LLM; they use test doubles. Evals with a real LLM are a separate manual job.
- Multi-stage Docker image from the first issue; `docker compose` starts the app and its dependencies.

## Alternatives considered
- **Poetry or pip-tools**: slower and more configuration than uv.
- **Python 3.13**: fallback if a dependency breaks on 3.14 (as of 2026-12-19, LangGraph does not yet declare 3.14 on PyPI, although it allows it).

## Consequences
- CI is green from the first PR and every issue keeps it green.
- If we drop to 3.13, it is recorded here with the dependency that forced it.
