"""Load the coverage rules and the policy wording before the app accepts requests.

The parsers live in `rules/` and `domain/`, which open no files; this module reads them.
"""

from collections.abc import Callable
from pathlib import Path

from claims_assistant.config import Settings
from claims_assistant.domain import Clause, parse_policy_wording
from claims_assistant.rules import (
    CoverageRules,
    parse_coverage_rules,
    validate_rules_against_wording,
)


class StartupError(RuntimeError):
    """The app cannot start. The message names the file and what is wrong with it."""


def load_coverage(settings: Settings) -> tuple[CoverageRules, tuple[Clause, ...]]:
    """Return the rules and the wording's clauses, once every cited clause is known to exist."""
    clauses = _load("policy wording", settings.policy_wording_path, parse_policy_wording)
    rules = _load("coverage rules", settings.rules_path, parse_coverage_rules)
    try:
        validate_rules_against_wording(rules, clauses)
    except ValueError as error:
        raise StartupError(
            f"coverage rules {settings.rules_path} do not match the policy wording "
            f"{settings.policy_wording_path}: {error}"
        ) from error
    return rules, tuple(clauses)


def _load[T](what: str, path: Path, parse: Callable[[str], T]) -> T:
    try:
        return parse(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:  # ValueError includes text that is not UTF-8
        raise StartupError(f"cannot load the {what} from {path}: {error}") from error
