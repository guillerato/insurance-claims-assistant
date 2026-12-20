# ADR-0006: Python 3.14 with uv, ruff, mypy, pytest, CI and Docker from the first phase-1 issues

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review); 2026-12-20 (the skeleton, CI and Docker arrive in the first phase-1 issues #2, #3 and #4, not all in the first one)

## Context
We want visible quality from day one and a reproducible environment locally (WSL), in CI and in deployment.

## Decision
- Python 3.14 pinned with `uv python pin`; dependencies in `pyproject.toml` and `uv.lock`.
- FastAPI for the API, LangGraph for the agent and LlamaIndex for RAG.
- ruff (lint and format), mypy in strict mode and pytest from the project skeleton (#2). GitHub Actions CI runs all four on every push and PR from #3 onward.
- Tests never call a real LLM; they use test doubles. Evals with a real LLM are run by hand: locally in phase 1, as a manual workflow in phase 2.
- Multi-stage Docker image from #4, the third phase-1 issue; `docker compose` starts the app and its dependencies.

## Alternatives considered
- **Poetry or pip-tools**: slower and more configuration than uv.
- **Python 3.13 as a fallback**: not needed. On 2026-12-20 the full planned dependency set (FastAPI, LangGraph, LlamaIndex, FastEmbed with onnxruntime, the Qdrant client, SQLAlchemy, Alembic, psycopg, the Anthropic SDK and Langfuse) resolved with binary wheels on Python 3.14.

## Consequences
- CI is green from #3 onward and every later issue keeps it green.
- Python 3.14 is fixed: there is no fallback version.
