"""Parse the coverage rules and check them against the policy wording. Both take loaded data."""

from collections.abc import Iterable

import yaml

from claims_assistant.domain import Clause
from claims_assistant.rules.models import CoverageRules


class _StrictLoader(yaml.SafeLoader):
    """`SafeLoader` that rejects duplicate keys; PyYAML silently keeps the last one."""

    def compose_mapping_node(self, anchor: dict[str, yaml.Node]) -> yaml.MappingNode:
        node = super().compose_mapping_node(anchor)
        seen: set[tuple[str, str]] = set()
        for key, _ in node.value:
            if not isinstance(key, yaml.ScalarNode):
                continue
            if (key.tag, key.value) in seen:
                raise yaml.MarkedYAMLError(
                    problem=f"duplicate key '{key.value}'", problem_mark=key.start_mark
                )
            seen.add((key.tag, key.value))
        return node


def parse_coverage_rules(text: str) -> CoverageRules:
    """Read the rules from YAML text. Raises `ValueError` if anything in it is wrong."""
    try:
        data = yaml.load(text, Loader=_StrictLoader)
    except yaml.YAMLError as error:
        raise ValueError(f"invalid YAML: {error}") from error
    except Exception as error:
        # PyYAML lets plain errors escape, such as a KeyError for `!!bool maybe`.
        raise ValueError(f"invalid YAML: {type(error).__name__}: {error}") from error
    return CoverageRules.model_validate(data)


def validate_rules_against_wording(rules: CoverageRules, clauses: Iterable[Clause]) -> None:
    """Raise `ValueError` naming every clause a rule cites that the policy wording lacks."""
    known = {clause.clause_id for clause in clauses}
    missing = [
        f"{rule.clause_id} (rule {rule.id})" for rule in rules.rules if rule.clause_id not in known
    ]
    if missing:
        raise ValueError(f"clauses missing from the policy wording: {', '.join(missing)}")
