"""What the triage graph carries from node to node, and the steps it records."""

import operator
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, TypedDict

from pydantic import Field

from claims_assistant.adapters.classifier import Classification
from claims_assistant.adapters.llm_usage import LlmUsage
from claims_assistant.domain import Claim, Clause, Policy, ReviewReason, TriageResult
from claims_assistant.domain.base import DomainModel, NonBlankStr
from claims_assistant.rules import RuleOutcome


class StepStatus(StrEnum):
    """`REVIEW` is the step that found the doubt, not the one that sends the case to review."""

    OK = "ok"
    DEGRADED = "degraded"
    REVIEW = "review"


class Step(DomainModel):
    """What one node did.

    `detail` never repeats what the policyholder wrote. `cost_usd` is 0 if the node calls no LLM and
    `None` if the cost is not known; it has no default so that nobody forgets it.
    """

    node: NonBlankStr
    status: StepStatus = StepStatus.OK
    detail: NonBlankStr | None = None
    usage: LlmUsage | None = None
    cost_usd: Annotated[Decimal, Field(ge=0)] | None


class TriageInput(TypedDict):
    """`raw_claim` is not validated, so that a missing field reaches human review."""

    raw_claim: object


class TriageOutput(TypedDict):
    result: TriageResult
    steps: Annotated[list[Step], operator.add]


class TriageState(TypedDict, total=False):
    """A field is absent until its node has run. Only `steps` is written more than once."""

    raw_claim: object
    claim: Claim
    classification: Classification
    policy: Policy
    outcome: RuleOutcome
    supporting_clauses: tuple[Clause, ...]
    justification: str
    review_reason: ReviewReason
    steps: Annotated[list[Step], operator.add]
    result: TriageResult
