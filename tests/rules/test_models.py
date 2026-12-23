from decimal import Decimal

import pytest
from pydantic import ValidationError

from claims_assistant.domain import ReviewReason, Verdict
from claims_assistant.rules import CoverageRule, RuleConditions, RuleOutcome


def test_a_rule_with_deductible_must_be_covered() -> None:
    with pytest.raises(ValidationError, match="deductible_applies needs verdict covered"):
        CoverageRule(
            id="collision-third-party",
            when=RuleConditions(policy_in_force=True),
            verdict=Verdict.NOT_COVERED,
            clause_id="2.2.2",
            deductible_applies=True,
        )


def test_decided_outcome_is_valid() -> None:
    outcome = RuleOutcome(
        verdict=Verdict.COVERED,
        rule_id="collision-comprehensive",
        clause_id="3.1.1",
        deductible_eur=Decimal(300),
    )

    assert outcome.review_reason is None


def test_review_outcome_is_valid() -> None:
    outcome = RuleOutcome(verdict=Verdict.HUMAN_REVIEW, review_reason=ReviewReason.CONTRADICTION)

    assert outcome.rule_id is None
    assert outcome.clause_id is None


@pytest.mark.parametrize("verdict", [Verdict.COVERED, Verdict.NOT_COVERED])
@pytest.mark.parametrize(
    ("rule_id", "clause_id", "reason"),
    [
        (None, "3.1.1", None),
        ("a-rule", None, None),
        ("a-rule", "3.1.1", ReviewReason.CONTRADICTION),
    ],
)
def test_decided_outcome_needs_rule_and_clause_and_no_reason(
    verdict: Verdict, rule_id: str | None, clause_id: str | None, reason: ReviewReason | None
) -> None:
    with pytest.raises(ValidationError, match="a decided outcome"):
        RuleOutcome(verdict=verdict, rule_id=rule_id, clause_id=clause_id, review_reason=reason)


@pytest.mark.parametrize(
    ("rule_id", "clause_id", "reason"),
    [
        (None, None, None),
        ("a-rule", None, ReviewReason.CONTRADICTION),
        (None, "3.1.1", ReviewReason.CONTRADICTION),
    ],
)
def test_review_outcome_needs_a_reason_and_no_rule_or_clause(
    rule_id: str | None, clause_id: str | None, reason: ReviewReason | None
) -> None:
    with pytest.raises(ValidationError, match="an outcome in human review"):
        RuleOutcome(
            verdict=Verdict.HUMAN_REVIEW,
            rule_id=rule_id,
            clause_id=clause_id,
            review_reason=reason,
        )


def test_only_a_covered_outcome_carries_a_deductible() -> None:
    with pytest.raises(ValidationError, match="only a covered outcome"):
        RuleOutcome(
            verdict=Verdict.NOT_COVERED,
            rule_id="a-rule",
            clause_id="2.2.2",
            deductible_eur=Decimal(300),
        )
