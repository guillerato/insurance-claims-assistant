import logging
from collections.abc import Iterator

import pytest

from claims_assistant.api.app import LOGGER_NAME, create_app
from claims_assistant.config import Settings


@pytest.fixture(autouse=True)
def package_logger() -> Iterator[logging.Logger]:
    """Start and end each test with no handlers on the package logger.

    The handler binds `sys.stderr` when it is created, so it must be created inside the test,
    after capsys has replaced stderr.
    """
    logger = logging.getLogger(LOGGER_NAME)
    saved_handlers, saved_level = logger.handlers[:], logger.level
    logger.handlers.clear()
    yield logger
    logger.handlers[:] = saved_handlers
    logger.setLevel(saved_level)


def test_info_record_is_printed_when_log_level_is_info(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LOG_LEVEL", "INFO")
    create_app(Settings(_env_file=None))

    logging.getLogger(f"{LOGGER_NAME}.test").info("registro visible")
    logging.getLogger(f"{LOGGER_NAME}.test").debug("registro oculto")

    stderr = capsys.readouterr().err
    assert "INFO claims_assistant.test: registro visible" in stderr
    assert "registro oculto" not in stderr


def test_create_app_twice_attaches_one_handler(package_logger: logging.Logger) -> None:
    create_app(Settings(_env_file=None))
    create_app(Settings(_env_file=None))

    assert len(package_logger.handlers) == 1
