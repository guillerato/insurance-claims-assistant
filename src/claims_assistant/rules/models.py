"""Coverage rules as declared in the YAML, and the outcome of applying them."""

from decimal import Decimal
from itertools import product
from typing import Annotated, Literal, Self

from pydantic import Field, StrictBool, model_validator

from claims_assistant.domain import ClaimType, ClauseId, CoverageTier, ReviewReason, Verdict
from claims_assistant.domain.base import DomainModel, NonBlankStr


class RuleConditions(DomainModel):
    """When a rule applies. A claim type or tier left out means any.

    `policy_in_force` is mandatory, so no rule can forget the validity period.
    """

    policy_in_force: StrictBool
    claim_type: ClaimType | None = None
    coverage_tier: CoverageTier | None = None

    def match(
        self, *, policy_in_force: bool, claim_type: ClaimType, coverage_tier: CoverageTier
    ) -> bool:
        return (
            self.policy_in_force is policy_in_force
            and self.claim_type in (None, claim_type)
            and self.coverage_tier in (None, coverage_tier)
        )


class CoverageRule(DomainModel):
    """One rule: its conditions, its verdict and the policy wording clause that backs it.

    A rule always decides. Human review comes from the engine, never from a rule.
    """

    id: NonBlankStr
    when: RuleConditions
    verdict: Literal[Verdict.COVERED, Verdict.NOT_COVERED]
    clause_id: ClauseId
    deductible_applies: StrictBool = False

    @model_validator(mode="after")
    def _check_deductible(self) -> Self:
        if self.deductible_applies and self.verdict is not Verdict.COVERED:
            raise ValueError("deductible_applies needs verdict covered")
        return self


class CoverageRules(DomainModel):
    """The whole rule set. At most one rule applies to any claim, so their order is irrelevant."""

    rules: Annotated[tuple[CoverageRule, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _check_unique_ids(self) -> Self:
        seen: set[str] = set()
        for rule in self.rules:
            if rule.id in seen:
                raise ValueError(f"duplicate rule id {rule.id}")
            seen.add(rule.id)
        return self

    @model_validator(mode="after")
    def _check_no_overlap(self) -> Self:
        for in_force, claim_type, tier in product((True, False), ClaimType, CoverageTier):
            ids = [
                rule.id
                for rule in self.rules
                if rule.when.match(
                    policy_in_force=in_force, claim_type=claim_type, coverage_tier=tier
                )
            ]
            if len(ids) > 1:
                raise ValueError(
                    f"rules {', '.join(ids)} overlap for claim type {claim_type}, "
                    f"tier {tier}, policy_in_force {str(in_force).lower()}"
                )
        return self


class RuleOutcome(DomainModel):
    """What the engine decides: a verdict with its rule and clause, or human review with a reason.

    `deductible_eur` is what the policyholder pays first on a covered claim. It is `None` when the
    policy has no deductible or the applied rule is not subject to one.
    """

    verdict: Verdict
    rule_id: NonBlankStr | None = None
    clause_id: ClauseId | None = None
    review_reason: ReviewReason | None = None
    deductible_eur: Annotated[Decimal, Field(gt=0)] | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.verdict is Verdict.HUMAN_REVIEW:
            if self.review_reason is None or self.rule_id or self.clause_id:
                raise ValueError(
                    "an outcome in human review needs a review reason and no rule or clause"
                )
        elif self.rule_id is None or self.clause_id is None or self.review_reason is not None:
            raise ValueError("a decided outcome needs a rule and a clause, and no review reason")
        if self.deductible_eur is not None and self.verdict is not Verdict.COVERED:
            raise ValueError("only a covered outcome can carry a deductible")
        return self
