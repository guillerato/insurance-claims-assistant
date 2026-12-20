# ADR-0010: Postgres for claims and agent state

- **Status**: Accepted
- **Date**: 2026-12-19

## Context
We need to store claims, their results and cost, and the graph state while a case waits for human review (LangGraph checkpointer). The app runs in a container on the VPS and on Azure Container Apps.

## Decision
Postgres as the only database:
- Our own tables for claims and results (SQLAlchemy and Alembic).
- `langgraph-checkpoint-postgres` to pause and resume the graph.
- Created from Dokploy on the VPS; Azure Database for PostgreSQL Flexible Server on Azure.

## Alternatives considered
- **SQLite**: simpler locally, but on Azure Container Apps the persistent volume is Azure Files (SMB), where SQLite file locking is unreliable.
- **MongoDB** (listed in the job offer): adds nothing over Postgres for fixed-structure data; can be mentioned as an alternative.

## Consequences
- `docker compose` includes Postgres from the skeleton onwards.
- Tests use a throwaway database in a container.
