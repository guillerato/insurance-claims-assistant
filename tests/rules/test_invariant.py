"""ADR-0004: whatever the LLM returns, the outcome is the one without signals or human review."""

from datetime import date
from itertools import product

import pytest

from claims_assistant.domain import (
    ClaimFacts,
    ClaimType,
    CoverageTier,
    ExclusionSignal,
    Verdict,
)
from claims_assistant.rules import CoverageRules, evaluate
from tests.rules.test_engine import (
    DAY_AFTER,
    DAY_BEFORE,
    DEDUCTIBLE,
    IN_PERIOD,
    ONLY_COLLISION_RULE,
    RULES,
    no_signals,
    notification,
    policy,
)

CLASSIFIED_TYPES = (*ClaimType, None)
EXCLUSIONS = ((), *((signal,) for signal in ExclusionSignal), tuple(ExclusionSignal))
CONTRADICTIONS = ((), ("Dice otra fecha.",), ("Dice otra fecha.", "Dice otro coche."))

ALL_FACTS = [
    ClaimFacts(
        classified_claim_type=classified,
        exclusion_signals=exclusions,
        contradictions=contradictions,
    )
    for classified, exclusions, contradictions in product(
        CLASSIFIED_TYPES, EXCLUSIONS, CONTRADICTIONS
    )
]


@pytest.mark.parametrize("rules", [RULES, ONLY_COLLISION_RULE], ids=["all-rules", "one-rule"])
@pytest.mark.parametrize("date_of_loss", [DAY_BEFORE, IN_PERIOD, DAY_AFTER])
@pytest.mark.parametrize("tier", CoverageTier)
@pytest.mark.parametrize("claim_type", ClaimType)
def test_claim_facts_only_move_the_outcome_towards_review(
    claim_type: ClaimType, tier: CoverageTier, date_of_loss: date, rules: CoverageRules
) -> None:
    claim = notification(claim_type, date_of_loss)
    customer_policy = policy(tier, DEDUCTIBLE if tier is CoverageTier.COMPREHENSIVE else None)
    without_signals = evaluate(claim, no_signals(claim_type), customer_policy, rules)

    for facts in ALL_FACTS:
        outcome = evaluate(claim, facts, customer_policy, rules)

        if facts == no_signals(claim_type):
            assert outcome == without_signals
        else:
            # Stronger than the invariant: no signal is ever ignored.
            assert outcome.verdict is Verdict.HUMAN_REVIEW, facts
