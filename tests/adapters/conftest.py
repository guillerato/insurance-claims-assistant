"""A Postgres database with the migration applied, created for one test and then dropped."""

from collections.abc import Iterator
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from pydantic import SecretStr
from sqlalchemy import create_engine, make_url, pool, text

from tests.conftest import service_address


def alembic_config() -> Config:
    return Config("alembic.ini")


@pytest.fixture
def database_url() -> Iterator[SecretStr]:
    """Only for tests marked `integration("postgres")`. The container's own data is not touched.

    The user and the password are the defaults of docker compose.
    """
    server = make_url(f"postgresql+psycopg://postgres:postgres@{service_address('postgres')}")
    name = f"test_{uuid4().hex}"
    admin = create_engine(
        server.set(database="postgres"), isolation_level="AUTOCOMMIT", poolclass=pool.NullPool
    )
    with admin.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    try:
        url = server.set(database=name).render_as_string(hide_password=False)
        with pytest.MonkeyPatch.context() as patch:
            patch.setenv("DATABASE_URL", url)
            command.upgrade(alembic_config(), "head")
        yield SecretStr(url)
    finally:
        with admin.connect() as connection:
            connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
