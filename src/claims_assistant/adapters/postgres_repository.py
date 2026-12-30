"""Cases in Postgres (ADR-0010). `migrations/` creates these tables.

Personal data is in `claims.raw_claim` and, because a contradiction can repeat what the policyholder
wrote, in `triage_results.facts`. The figures (cost, review rate) never need either column.
"""

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    Numeric,
    RowMapping,
    Table,
    Text,
    Uuid,
    insert,
    select,
)
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from claims_assistant.adapters.claim_repository import ClaimRepositoryError, StoredClaim

logger = logging.getLogger(__name__)

metadata = MetaData(
    naming_convention={"pk": "pk_%(table_name)s", "fk": "fk_%(table_name)s_%(column_0_name)s"}
)

claims = Table(
    "claims",
    metadata,
    Column("id", Uuid, primary_key=True),
    Column("received_at", DateTime(timezone=True), nullable=False),
    # `json` and not `jsonb`, which rejects the character \u0000 and reorders the fields.
    Column("raw_claim", JSON, nullable=False),
)

# Amounts are `numeric` without a scale: with one, "300" would come back as "300.00".
triage_results = Table(
    "triage_results",
    metadata,
    Column("claim_id", ForeignKey(claims.c.id, ondelete="CASCADE"), primary_key=True),
    Column("status", Text, nullable=False),
    Column("verdict", Text, nullable=False),
    Column("decided_by", Text),
    Column("cited_clauses", JSON, nullable=False),
    Column("justification", Text),
    Column("review_reason", Text),
    Column("facts", JSON(none_as_null=True)),
    Column("deductible_eur", Numeric),
    Column("cost_usd", Numeric),  # null: unknown
)

triage_steps = Table(
    "triage_steps",
    metadata,
    Column("claim_id", ForeignKey(claims.c.id, ondelete="CASCADE"), primary_key=True),
    Column("position", Integer, primary_key=True, autoincrement=False),
    Column("node", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("detail", Text),
    Column("usage", JSON(none_as_null=True)),
    Column("cost_usd", Numeric),  # null: unknown
)


def _to_json(value: object) -> str:
    return json.dumps(value, allow_nan=False)


def create_engine(database_url: SecretStr) -> AsyncEngine:
    """Build the connection pool. It connects on first use. The caller disposes of it."""
    return create_async_engine(
        database_url.get_secret_value(),
        # Tests a connection before using it, so that a restart of Postgres fails no request.
        pool_pre_ping=True,
        hide_parameters=True,
        json_serializer=_to_json,
    )


class PostgresClaimRepository:
    """The caller owns `engine`. `timeout` limits each call, connecting included.

    If Postgres stops answering in the middle of a query, a call can take 10 s more: the driver
    spends them trying to cancel it.
    """

    def __init__(self, engine: AsyncEngine, *, timeout: float = 5.0) -> None:
        self._engine = engine
        self._timeout = timeout

    async def check(self) -> None:
        # Reads a table, so it also fails if the migration has not run.
        async def read(connection: AsyncConnection) -> None:
            await connection.execute(select(claims.c.id).limit(1))

        await self._transaction("check", read)

    async def save(self, case: StoredClaim) -> None:
        await self._transaction("save", lambda connection: _insert(connection, case))

    async def get(self, claim_id: UUID) -> StoredClaim | None:
        return await self._transaction("get", lambda connection: _select(connection, claim_id))

    async def _transaction[T](
        self, action: str, work: Callable[[AsyncConnection], Awaitable[T]]
    ) -> T:
        """Do `work` and commit, or turn any failure into a `ClaimRepositoryError`.

        Broad on purpose: the message of a database error can quote the row, even with
        `hide_parameters`, and that of a validation error quotes the value. So only the type gets
        out. The new error is raised outside `except`, and this is not a context manager, because
        either would chain the old error to it and show it in the traceback.
        """
        try:
            async with asyncio.timeout(self._timeout), self._engine.begin() as connection:
                return await work(connection)
        except Exception as error:
            kind = _kind(error)
        logger.error("could not %s a claim: %s", action, kind)
        raise ClaimRepositoryError(f"could not {action} a claim: {kind}")


async def _insert(connection: AsyncConnection, case: StoredClaim) -> None:
    result = case.result.model_dump(mode="json") | {
        # As `Decimal`: the JSON has them as text.
        "deductible_eur": case.result.deductible_eur,
        "cost_usd": case.result.cost_usd,
    }
    steps = [
        step.model_dump(mode="json")
        | {"claim_id": case.claim_id, "position": position, "cost_usd": step.cost_usd}
        for position, step in enumerate(case.steps)
    ]
    await connection.execute(
        insert(claims).values(id=case.claim_id, received_at=case.received_at, raw_claim=case.claim)
    )
    await connection.execute(insert(triage_results).values(claim_id=case.claim_id, **result))
    if steps:
        await connection.execute(insert(triage_steps), steps)


async def _select(connection: AsyncConnection, claim_id: UUID) -> StoredClaim | None:
    found = await connection.execute(
        select(claims.c.received_at, claims.c.raw_claim, triage_results)
        .join_from(claims, triage_results)
        .where(claims.c.id == claim_id)
    )
    row = found.mappings().one_or_none()
    if row is None:
        return None
    steps = await connection.execute(
        select(triage_steps)
        .where(triage_steps.c.claim_id == claim_id)
        .order_by(triage_steps.c.position)
    )
    return StoredClaim.model_validate(
        {
            "claim_id": claim_id,
            "received_at": row["received_at"],
            "claim": row["raw_claim"],
            "result": _without(row, "claim_id", "received_at", "raw_claim"),
            "steps": [_without(step, "claim_id", "position") for step in steps.mappings()],
        }
    )


def _kind(error: Exception) -> str:
    """Name the error, and the driver's own one if there is one, as in `IntegrityError
    (UniqueViolation)`.
    """
    name = type(error).__name__
    if isinstance(error, DBAPIError) and error.orig is not None:
        return f"{name} ({type(error.orig).__name__})"
    return name


def _without(row: RowMapping, *names: str) -> dict[str, object]:
    return {str(key): value for key, value in row.items() if key not in names}
