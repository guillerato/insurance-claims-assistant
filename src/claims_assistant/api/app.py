"""FastAPI application factory.

Served with `uvicorn --factory claims_assistant.api.app:create_app`, so importing this module
reads no settings and has no side effects.
"""

import logging

from fastapi import FastAPI

from claims_assistant.api.health import router as health_router
from claims_assistant.api.startup import load_coverage
from claims_assistant.config import LogLevel, Settings, get_settings

LOGGER_NAME = "claims_assistant"
_HANDLER_NAME = "claims_assistant.stream"
_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def _configure_logging(level: LogLevel) -> None:
    """Set the package logger level and attach its stream handler once."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(level)
    if not any(handler.get_name() == _HANDLER_NAME for handler in logger.handlers):
        handler = logging.StreamHandler()
        handler.set_name(_HANDLER_NAME)
        handler.setFormatter(logging.Formatter(_LOG_FORMAT))
        logger.addHandler(handler)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API. Tests pass their own `Settings`; the server uses the environment.

    Raises `StartupError` if the coverage rules or the policy wording are not usable, which stops
    the server before it accepts requests.
    """
    settings = settings or get_settings()
    _configure_logging(settings.log_level)

    coverage_rules, policy_wording = load_coverage(settings)

    app = FastAPI(title=settings.app_name)
    app.state.coverage_rules = coverage_rules
    app.state.policy_wording = policy_wording
    app.include_router(health_router)
    return app
