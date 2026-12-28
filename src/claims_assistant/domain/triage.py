"""The outcome of triaging a claim."""

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, model_validator

from claims_assistant.domain.base import DomainModel, NonBlankStr
from claims_assistant.domain.facts import ClaimFacts
from claims_assistant.domain.wording import Clause


class Verdict(StrEnum):
    COVERED = "covered"
    NOT_COVERED = "not_covered"
    HUMAN_REVIEW = "human_review"


class ReviewReason(StrEnum):
    """Why a case goes to human review (ADR-0014, ADR-0017).

    `SERVICE_UNAVAILABLE` is a service that failed or did not answer. `UNUSABLE_ANSWER` is one that
    answered with nothing we can use.
    """

    MISSING_FIELD = "missing_field"
    CONTRADICTION = "contradiction"
    POSSIBLE_EXCLUSION = "possible_exclusion"
    CLAIM_TYPE_MISMATCH = "claim_type_mismatch"
    NO_RULE_APPLIES = "no_rule_applies"
    FAILED_CITATION_CHECK = "failed_citation_check"
    SERVICE_UNAVAILABLE = "service_unavailable"
    POLICY_NOT_FOUND = "policy_not_found"
    UNUSABLE_ANSWER = "unusable_answer"


class ClaimStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    CLOSED = "closed"


class DecidedBy(StrEnum):
    RULES = "rules"
    CLAIMS_HANDLER = "claims_handler"


class TriageResult(DomainModel):
    """Result of a claim. Only the combinations described in ADR-0014 are valid.

    A pending case has verdict `human_review`, a review reason and no `decided_by`. A case closed
    by the rules has a cited clause and a justification, and no review reason. A case closed by
    the claims handler keeps the reason it was reviewed for.

    `facts` has every signal and contradiction the classifier found, or `None` if it did not
    answer. `cost_usd` is `None` when the cost is not known, and it has no default so that nobody
    forgets it.
    """

    status: ClaimStatus
    verdict: Verdict
    decided_by: DecidedBy | None = None
    cited_clauses: tuple[Clause, ...] = ()
    justification: NonBlankStr | None = None
    review_reason: ReviewReason | None = None
    facts: ClaimFacts | None = None
    deductible_eur: Annotated[Decimal, Field(gt=0)] | None = None
    cost_usd: Annotated[Decimal, Field(ge=0)] | None

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if self.status is ClaimStatus.PENDING_REVIEW:
            self._check_pending()
        else:
            self._check_closed()
        if self.deductible_eur is not None and self.verdict is not Verdict.COVERED:
            raise ValueError("only a covered case can carry a deductible")
        return self

    def _check_pending(self) -> None:
        if self.verdict is not Verdict.HUMAN_REVIEW:
            raise ValueError("a pending case must have verdict human_review")
        if self.decided_by is not None:
            raise ValueError("a pending case must not have decided_by")
        if self.review_reason is None:
            raise ValueError("a pending case needs a review reason")

    def _check_closed(self) -> None:
        if self.verdict is Verdict.HUMAN_REVIEW:
            raise ValueError("a closed case must not have verdict human_review")
        if self.decided_by is None:
            raise ValueError("a closed case needs decided_by")
        if self.decided_by is DecidedBy.CLAIMS_HANDLER:
            if self.review_reason is None:
                raise ValueError("a case closed by the claims handler must keep its review reason")
            return
        if self.review_reason is not None:
            raise ValueError("a case closed by the rules must not have a review reason")
        if not self.cited_clauses:
            raise ValueError("a case closed by the rules needs a cited clause")
        if self.justification is None:
            raise ValueError("a case closed by the rules needs a justification")
