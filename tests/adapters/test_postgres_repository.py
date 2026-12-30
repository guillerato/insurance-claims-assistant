"""What only a real Postgres can show: failures, privacy of the log, restarts and the migration."""

import logging
import traceback
from collections.abc import AsyncIterator, Iterator

import pytest
from alembic import command
from pydantic import SecretStr
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from claims_assistant.adapters.claim_repository import ClaimRepositoryError
from claims_assistant.adapters.postgres_repository import (
    PostgresClaimRepository,
    claims,
    create_engine,
    triage_results,
    triage_steps,
)
from tests.adapters.conftest import alembic_config
from tests.adapters.test_claim_repository import case
from tests.agent.bench import COLLISION, Bench, raw_claim

SECRET = "Irene 1003ZDF"
UNREACHABLE = SecretStr("postgresql+psycopg://postgres:sk-test@127.0.0.1:9/claims")


@pytest.fixture
async def engine(database_url: SecretStr) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(database_url)
    yield engine
    await engine.dispose()


@pytest.mark.anyio
@pytest.mark.integration("postgres")
async def test_a_database_error_never_shows_the_row(
    engine: AsyncEngine, caplog: pytest.LogCaptureFixture
) -> None:
    """Postgres quotes the row it rejects, and `hide_parameters` does not remove that."""
    rejected = await case(Bench(), {"description": SECRET})
    async with engine.begin() as connection:
        await connection.execute(
            text("ALTER TABLE claims ADD CONSTRAINT nothing_fits CHECK (false)")
        )
    # Without this the test would prove nothing.
    with pytest.raises(IntegrityError, match=SECRET):
        async with engine.begin() as connection:
            await connection.execute(
                claims.insert().values(
                    id=rejected.claim_id, received_at=rejected.received_at, raw_claim=rejected.claim
                )
            )
    caplog.clear()

    with caplog.at_level(logging.DEBUG), pytest.raises(ClaimRepositoryError) as caught:
        await PostgresClaimRepository(engine).save(rejected)

    message = "could not save a claim: IntegrityError (CheckViolation)"
    assert str(caught.value) == message
    assert message in caplog.messages
    assert SECRET not in caplog.text
    assert SECRET not in "".join(traceback.format_exception(caught.value))
    assert (caught.value.__cause__, caught.value.__context__) == (None, None)


@pytest.mark.anyio
@pytest.mark.integration("postgres")
async def test_a_case_that_fails_halfway_leaves_nothing(engine: AsyncEngine) -> None:
    repository = PostgresClaimRepository(engine)
    saved = await case(Bench(), raw_claim(COLLISION))
    async with engine.begin() as connection:
        await connection.execute(
            text("ALTER TABLE triage_steps ADD CONSTRAINT too_many CHECK (position < 3)")
        )

    with pytest.raises(ClaimRepositoryError):
        await repository.save(saved)

    async with engine.connect() as connection:
        for table in (claims, triage_results, triage_steps):
            assert await connection.scalar(select(func.count()).select_from(table)) == 0


@pytest.mark.anyio
@pytest.mark.integration("postgres")
async def test_connections_cut_by_a_restart_fail_no_request(engine: AsyncEngine) -> None:
    repository = PostgresClaimRepository(engine)
    await repository.check()  # leaves a connection in the pool
    other = create_engine(SecretStr(engine.url.render_as_string(hide_password=False)))
    async with other.connect() as connection:
        cut = await connection.scalar(
            text(
                "SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity"
                " WHERE datname = current_database() AND pid <> pg_backend_pid()"
            )
        )
    await other.dispose()
    assert cut == 1

    await repository.check()


@pytest.mark.anyio
@pytest.mark.integration("postgres")
async def test_a_database_that_does_not_answer_is_given_up(engine: AsyncEngine) -> None:
    async with engine.begin() as connection:
        await connection.execute(text("LOCK TABLE claims IN ACCESS EXCLUSIVE MODE"))

        with pytest.raises(ClaimRepositoryError, match="TimeoutError"):
            await PostgresClaimRepository(engine, timeout=0.2).check()


@pytest.mark.anyio
@pytest.mark.integration("postgres")
async def test_check_fails_without_the_tables(engine: AsyncEngine, database_url: SecretStr) -> None:
    async with engine.begin() as connection:
        await connection.execute(text("DROP TABLE claims CASCADE"))

    with pytest.raises(ClaimRepositoryError, match="UndefinedTable"):
        await PostgresClaimRepository(engine).check()


@pytest.mark.anyio
async def test_a_database_that_is_down_is_a_repository_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Port 9 of this machine is closed."""
    engine = create_engine(UNREACHABLE)

    with pytest.raises(ClaimRepositoryError, match="OperationalError"):
        await PostgresClaimRepository(engine).check()

    await engine.dispose()
    assert "sk-test" not in caplog.text


@pytest.mark.integration("postgres")
def test_the_migration_creates_the_tables_of_the_code(
    database_url: SecretStr, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url.get_secret_value())

    command.check(alembic_config())  # raises if a new migration is needed


@pytest.mark.integration("postgres")
def test_the_migration_can_be_undone_and_repeated(
    database_url: SecretStr, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DATABASE_URL", database_url.get_secret_value())

    command.downgrade(alembic_config(), "base")
    command.upgrade(alembic_config(), "head")
    command.upgrade(alembic_config(), "head")

    command.check(alembic_config())


@pytest.fixture
def _root_logger() -> Iterator[None]:
    """Put the root logger back, in case the migration changes it and the test fails."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.mark.usefixtures("_root_logger")
def test_running_alembic_leaves_the_loggers_alone(
    caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    """Otherwise a later test that reads the log could pass without checking anything.

    It only prints the SQL, so it needs no database.
    """
    logger = logging.getLogger("claims_assistant.test_alembic")
    root = logging.getLogger()
    before = root.handlers[:], root.level

    command.upgrade(alembic_config(), "head", sql=True)

    assert "CREATE TABLE triage_steps" in capsys.readouterr().out
    logger.warning("sigue visible")
    assert "sigue visible" in caplog.messages
    assert (root.handlers, root.level) == before
