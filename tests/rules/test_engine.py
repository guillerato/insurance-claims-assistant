"""The engine, run on a rule set built from the approved table. The real file has its own test."""

from datetime import date
from decimal import Decimal

import pytest

from claims_assistant.domain import (
    ClaimFacts,
    ClaimNotification,
    ClaimType,
    CoverageTier,
    ExclusionSignal,
    Policy,
    ReviewReason,
    Vehicle,
    Verdict,
)
from claims_assistant.rules import (
    CoverageRule,
    CoverageRules,
    RuleConditions,
    RuleOutcome,
    evaluate,
)
from tests.coverage_table import DEDUCTIBLE_CELL, IN_FORCE, OUTSIDE_VALIDITY

VALID_FROM = date(2026, 3, 10)
VALID_TO = date(2027, 3, 9)
DAY_BEFORE = date(2026, 3, 9)
DAY_AFTER = date(2027, 3, 10)
IN_PERIOD = date(2026, 6, 1)
DEDUCTIBLE = Decimal(300)


def _build_rules() -> CoverageRules:
    in_force = [
        {
            "id": f"{claim_type}-{tier}",
            "when": {"policy_in_force": True, "claim_type": claim_type, "coverage_tier": tier},
            "verdict": verdict,
            "clause_id": clause_id,
            "deductible_applies": (claim_type, tier) == DEDUCTIBLE_CELL,
        }
        for (claim_type, tier), (verdict, clause_id) in IN_FORCE.items()
    ]
    outside = {
        "id": "outside",
        "when": {"policy_in_force": False},
        "verdict": OUTSIDE_VALIDITY[0],
        "clause_id": OUTSIDE_VALIDITY[1],
    }
    return CoverageRules.model_validate({"rules": [*in_force, outside]})


RULES = _build_rules()
ONLY_COLLISION_RULE = CoverageRules(
    rules=(
        CoverageRule(
            id="collision-comprehensive",
            when=RuleConditions(
                policy_in_force=True,
                claim_type=ClaimType.COLLISION,
                coverage_tier=CoverageTier.COMPREHENSIVE,
            ),
            verdict=Verdict.COVERED,
            clause_id="3.1.1",
        ),
    )
)


def notification(claim_type: ClaimType, date_of_loss: date = IN_PERIOD) -> ClaimNotification:
    return ClaimNotification(
        policy_id="POL-1", date_of_loss=date_of_loss, declared_claim_type=claim_type
    )


def policy(tier: CoverageTier, deductible: Decimal | None = None) -> Policy:
    return Policy(
        policy_id="POL-1",
        coverage_tier=tier,
        deductible_eur=deductible,
        valid_from=VALID_FROM,
        valid_to=VALID_TO,
        vehicle=Vehicle(licence_plate="1234BCD", make="Seat", model="Ibiza"),
    )


def no_signals(claim_type: ClaimType) -> ClaimFacts:
    return ClaimFacts(classified_claim_type=claim_type, exclusion_signals=(), contradictions=())


def review(reason: ReviewReason) -> RuleOutcome:
    return RuleOutcome(verdict=Verdict.HUMAN_REVIEW, review_reason=reason)


OUTSIDE_OUTCOME = RuleOutcome(
    verdict=OUTSIDE_VALIDITY[0], rule_id="outside", clause_id=OUTSIDE_VALIDITY[1]
)


@pytest.mark.parametrize("date_of_loss", [VALID_FROM, IN_PERIOD, VALID_TO])
@pytest.mark.parametrize(("claim_type", "tier"), IN_FORCE)
def test_policy_in_force_follows_the_table(
    claim_type: ClaimType, tier: CoverageTier, date_of_loss: date
) -> None:
    """Both ends of the validity period are included."""
    verdict, clause_id = IN_FORCE[claim_type, tier]

    outcome = evaluate(
        notification(claim_type, date_of_loss), no_signals(claim_type), policy(tier), RULES
    )

    assert outcome == RuleOutcome(
        verdict=verdict, rule_id=f"{claim_type}-{tier}", clause_id=clause_id
    )


@pytest.mark.parametrize("date_of_loss", [DAY_BEFORE, DAY_AFTER])
@pytest.mark.parametrize(("claim_type", "tier"), IN_FORCE)
def test_loss_outside_the_validity_period_is_not_covered(
    claim_type: ClaimType, tier: CoverageTier, date_of_loss: date
) -> None:
    """Validity goes before the tier: an expired third-party policy cites 2.5.2, not 2.2.2."""
    outcome = evaluate(
        notification(claim_type, date_of_loss), no_signals(claim_type), policy(tier), RULES
    )

    assert outcome == OUTSIDE_OUTCOME


@pytest.mark.parametrize("claim_type", ClaimType)
def test_deductible_is_reported_only_for_a_covered_collision(claim_type: ClaimType) -> None:
    """It never changes the verdict: the rest of the outcome is the one without a deductible."""
    tier = CoverageTier.COMPREHENSIVE
    claim = notification(claim_type)
    without = evaluate(claim, no_signals(claim_type), policy(tier), RULES)

    outcome = evaluate(claim, no_signals(claim_type), policy(tier, DEDUCTIBLE), RULES)

    expected = DEDUCTIBLE if claim_type is ClaimType.COLLISION else None
    assert without.deductible_eur is None
    assert outcome.deductible_eur == expected
    assert outcome.model_copy(update={"deductible_eur": None}) == without


def test_deductible_is_not_reported_outside_the_validity_period() -> None:
    outcome = evaluate(
        notification(ClaimType.COLLISION, DAY_AFTER),
        no_signals(ClaimType.COLLISION),
        policy(CoverageTier.COMPREHENSIVE, DEDUCTIBLE),
        RULES,
    )

    assert outcome == OUTSIDE_OUTCOME


@pytest.mark.parametrize("date_of_loss", [IN_PERIOD, DAY_AFTER])
@pytest.mark.parametrize("tier", CoverageTier)
@pytest.mark.parametrize("signal", ExclusionSignal)
def test_any_exclusion_signal_goes_to_review(
    signal: ExclusionSignal, tier: CoverageTier, date_of_loss: date
) -> None:
    """Also when the rules would deny the claim, for example on an expired policy."""
    facts = ClaimFacts(
        classified_claim_type=ClaimType.GLASS, exclusion_signals=(signal,), contradictions=()
    )

    outcome = evaluate(notification(ClaimType.GLASS, date_of_loss), facts, policy(tier), RULES)

    assert outcome == review(ReviewReason.POSSIBLE_EXCLUSION)


@pytest.mark.parametrize("date_of_loss", [IN_PERIOD, DAY_AFTER])
def test_a_contradiction_goes_to_review(date_of_loss: date) -> None:
    facts = ClaimFacts(
        classified_claim_type=ClaimType.THEFT,
        exclusion_signals=(),
        contradictions=("Dice que ocurrió en otra fecha.",),
    )

    outcome = evaluate(
        notification(ClaimType.THEFT, date_of_loss),
        facts,
        policy(CoverageTier.COMPREHENSIVE),
        RULES,
    )

    assert outcome == review(ReviewReason.CONTRADICTION)


@pytest.mark.parametrize("date_of_loss", [IN_PERIOD, DAY_AFTER])
@pytest.mark.parametrize("classified", [ClaimType.COLLISION, ClaimType.THEFT, None])
def test_a_different_classified_type_goes_to_review(
    classified: ClaimType | None, date_of_loss: date
) -> None:
    """`None` means the description fits no claim type in scope, so it differs too."""
    facts = ClaimFacts(classified_claim_type=classified, exclusion_signals=(), contradictions=())

    outcome = evaluate(
        notification(ClaimType.GLASS, date_of_loss),
        facts,
        policy(CoverageTier.COMPREHENSIVE),
        RULES,
    )

    assert outcome == review(ReviewReason.CLAIM_TYPE_MISMATCH)


@pytest.mark.parametrize(
    ("classified", "contradictions", "reason"),
    [
        (ClaimType.THEFT, ("Dice otra cosa.",), ReviewReason.CLAIM_TYPE_MISMATCH),
        (ClaimType.THEFT, (), ReviewReason.CLAIM_TYPE_MISMATCH),
        (ClaimType.GLASS, ("Dice otra cosa.",), ReviewReason.CONTRADICTION),
    ],
    ids=["all-three", "mismatch-and-exclusion", "contradiction-and-exclusion"],
)
def test_the_most_basic_doubt_gives_the_reason(
    classified: ClaimType, contradictions: tuple[str, ...], reason: ReviewReason
) -> None:
    facts = ClaimFacts(
        classified_claim_type=classified,
        exclusion_signals=(ExclusionSignal.ALCOHOL_OR_DRUGS,),
        contradictions=contradictions,
    )

    outcome = evaluate(
        notification(ClaimType.GLASS), facts, policy(CoverageTier.COMPREHENSIVE), RULES
    )

    assert outcome == review(reason)


@pytest.mark.parametrize(
    ("claim_type", "tier", "date_of_loss"),
    [
        (ClaimType.GLASS, CoverageTier.COMPREHENSIVE, IN_PERIOD),
        (ClaimType.COLLISION, CoverageTier.THIRD_PARTY, IN_PERIOD),
        (ClaimType.COLLISION, CoverageTier.COMPREHENSIVE, DAY_AFTER),
    ],
    ids=["type", "tier", "validity"],
)
def test_no_matching_rule_goes_to_review(
    claim_type: ClaimType, tier: CoverageTier, date_of_loss: date
) -> None:
    outcome = evaluate(
        notification(claim_type, date_of_loss),
        no_signals(claim_type),
        policy(tier),
        ONLY_COLLISION_RULE,
    )

    assert outcome == review(ReviewReason.NO_RULE_APPLIES)
