"""Apply the coverage rules to a claim."""

from claims_assistant.domain import ClaimFacts, ClaimNotification, Policy, ReviewReason, Verdict
from claims_assistant.rules.models import CoverageRules, RuleOutcome


def evaluate(
    notification: ClaimNotification,
    claim_facts: ClaimFacts,
    policy: Policy,
    rules: CoverageRules,
) -> RuleOutcome:
    """Decide a claim from its declared facts, or send it to human review.

    The classifier's signals go first and win over any verdict, even a clear denial such as an
    expired policy (ADR-0004, ADR-0014). They can only cause a review: the function that decides
    never sees them.
    """
    reason = _review_reason(notification, claim_facts)
    if reason is not None:
        return RuleOutcome(verdict=Verdict.HUMAN_REVIEW, review_reason=reason)
    return _decide(notification, policy, rules)


def _review_reason(notification: ClaimNotification, claim_facts: ClaimFacts) -> ReviewReason | None:
    """The most basic doubt: which claim it is, whether its facts hold, whether it is excluded."""
    if claim_facts.classified_claim_type is not notification.declared_claim_type:
        return ReviewReason.CLAIM_TYPE_MISMATCH
    if claim_facts.contradictions:
        return ReviewReason.CONTRADICTION
    if claim_facts.exclusion_signals:
        return ReviewReason.POSSIBLE_EXCLUSION
    return None


def _decide(notification: ClaimNotification, policy: Policy, rules: CoverageRules) -> RuleOutcome:
    """Apply the one rule that matches the declared type, the date of loss and the policy."""
    in_force = policy.valid_from <= notification.date_of_loss <= policy.valid_to
    for rule in rules.rules:
        if rule.when.match(
            policy_in_force=in_force,
            claim_type=notification.declared_claim_type,
            coverage_tier=policy.coverage_tier,
        ):
            return RuleOutcome(
                verdict=rule.verdict,
                rule_id=rule.id,
                clause_id=rule.clause_id,
                deductible_eur=policy.deductible_eur if rule.deductible_applies else None,
            )
    return RuleOutcome(verdict=Verdict.HUMAN_REVIEW, review_reason=ReviewReason.NO_RULE_APPLIES)
