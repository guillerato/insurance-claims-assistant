"""Checks on the real `rules/coverage.yaml`. The loader and engine are tested in `tests/rules/`."""

from pathlib import Path

import pytest

from claims_assistant.domain import (
    Claim,
    ClaimFacts,
    ClaimType,
    CoverageTier,
    Policy,
    Verdict,
    parse_policy_wording,
)
from claims_assistant.rules import (
    CoverageRules,
    evaluate,
    parse_coverage_rules,
    validate_rules_against_wording,
)
from tests.coverage_table import DEDUCTIBLE_CELL, IN_FORCE, OUTSIDE_VALIDITY
from tests.test_policy_wording import CLAUSES_BEHIND_VERDICTS, WORDING_PATH
from tests.test_sample_data import COMPLETE_CLAIM_FILES, DATA_DIR, load_json

RULES_PATH = Path(__file__).resolve().parents[1] / "rules" / "coverage.yaml"

# Sample claim -> verdict, clause and deductible, with a description that raises no signal.
SAMPLE_OUTCOMES = {
    "collision-comprehensive-deductible": (Verdict.COVERED, "3.1.1", 300),
    "collision-extended-third-party": (Verdict.NOT_COVERED, "2.3.2", None),
    "glass-extended-third-party": (Verdict.COVERED, "4.1.1", None),
    "glass-third-party": (Verdict.NOT_COVERED, "2.2.2", None),
    "hail-comprehensive": (Verdict.COVERED, "6.1.1", None),
    "theft-comprehensive": (Verdict.COVERED, "5.1.1", None),
    "theft-expired-policy": (Verdict.NOT_COVERED, "2.5.2", None),
}


@pytest.fixture(scope="module")
def rules() -> CoverageRules:
    return parse_coverage_rules(RULES_PATH.read_text(encoding="utf-8"))


def test_every_cited_clause_exists_in_the_wording(rules: CoverageRules) -> None:
    clauses = parse_policy_wording(WORDING_PATH.read_text(encoding="utf-8"))

    validate_rules_against_wording(rules, clauses)


def test_cited_clauses_are_the_ones_the_wording_test_protects(rules: CoverageRules) -> None:
    assert {rule.clause_id for rule in rules.rules} == CLAUSES_BEHIND_VERDICTS.keys()


def test_there_is_one_rule_per_cell_plus_the_validity_rule(rules: CoverageRules) -> None:
    table = {
        (rule.when.claim_type, rule.when.coverage_tier): (rule.verdict, rule.clause_id)
        for rule in rules.rules
        if rule.when.policy_in_force
    }
    outside = [rule for rule in rules.rules if not rule.when.policy_in_force]

    assert table == IN_FORCE
    assert len(rules.rules) == len(IN_FORCE) + 1
    assert [(rule.when.claim_type, rule.when.coverage_tier) for rule in outside] == [(None, None)]
    assert (outside[0].verdict, outside[0].clause_id) == OUTSIDE_VALIDITY


def test_table_has_every_claim_type_and_tier() -> None:
    """A new claim type or tier must get its rules, not fall through to human review."""
    assert IN_FORCE.keys() == {(claim, tier) for claim in ClaimType for tier in CoverageTier}


def test_deductible_applies_only_to_a_comprehensive_collision(rules: CoverageRules) -> None:
    for rule in rules.rules:
        cell = (rule.when.claim_type, rule.when.coverage_tier)
        assert rule.deductible_applies is (cell == DEDUCTIBLE_CELL), rule.id


def test_every_complete_sample_claim_has_an_expected_outcome() -> None:
    assert SAMPLE_OUTCOMES.keys() == {path.stem for path in COMPLETE_CLAIM_FILES}


@pytest.mark.parametrize(("name", "expected"), SAMPLE_OUTCOMES.items())
def test_sample_claims_get_their_expected_outcome(
    rules: CoverageRules, name: str, expected: tuple[Verdict, str, int | None]
) -> None:
    claim = Claim.model_validate(load_json(DATA_DIR / "claims" / f"{name}.json"))
    notification = claim.notification
    policy = Policy.model_validate(
        load_json(DATA_DIR / "policies" / f"{notification.policy_id}.json")
    )
    facts = ClaimFacts(
        classified_claim_type=notification.declared_claim_type,
        exclusion_signals=(),
        contradictions=(),
    )

    outcome = evaluate(notification, facts, policy, rules)

    assert (outcome.verdict, outcome.clause_id, outcome.deductible_eur) == expected
