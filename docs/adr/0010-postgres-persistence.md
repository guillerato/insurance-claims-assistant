# ADR-0010: Postgres for claims and agent state

- **Status**: Accepted
- **Date**: 2026-12-19
- **Amended**: 2026-12-20 (pre-implementation architecture review)

## Context
We need to store claims, their results and cost, and the graph state while a case waits for human review (LangGraph checkpointer). The app runs in a container on the VPS and on Azure Container Apps.

## Decision
Postgres as the only database:
- Our own tables for claims and results (SQLAlchemy and Alembic), behind a repository interface in `adapters/`.
- `langgraph-checkpoint-postgres` to pause and resume the graph (phase 2).
- Created from Dokploy on the VPS; Azure Database for PostgreSQL Flexible Server on Azure.

## Alternatives considered
- **SQLite**: simpler locally, but on Azure Container Apps the persistent volume is Azure Files (SMB), where SQLite file locking is unreliable.
- **MongoDB** (listed in the job offer): adds nothing over Postgres for fixed-structure data; can be mentioned as an alternative.

## Consequences
- `docker compose` includes Postgres from the Docker issue onwards.
- API tests use an in-memory fake of the repository. One test marked `integration` runs the migration and the real repository against a Postgres container: CI provides it as a service container, and locally the test is skipped when Postgres is not available.
