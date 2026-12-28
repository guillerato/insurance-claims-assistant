"""Signals the classifier extracts from the free-text description."""

from enum import StrEnum

from claims_assistant.domain.base import DomainModel, NonBlankStr
from claims_assistant.domain.claim import ClaimType


class ExclusionSignal(StrEnum):
    """Signs of a possible exclusion. Any of them sends the case to human review.

    `OUTSIDE_TERRITORY` is a loss outside the countries of clause 2.6.1. `MANIPULATION_ATTEMPT` is
    not an exclusion of the policy: the description gives instructions to the system, so a person
    must read it. `OTHER` is any exclusion without a value of its own.
    """

    ALCOHOL_OR_DRUGS = "alcohol_or_drugs"
    INVALID_LICENCE = "invalid_licence"
    INTENTIONAL_ACT = "intentional_act"
    RACING = "racing"
    COMMERCIAL_USE = "commercial_use"
    GROSS_NEGLIGENCE = "gross_negligence"
    ITEM_NOT_COVERED = "item_not_covered"
    OUTSIDE_TERRITORY = "outside_territory"
    MANIPULATION_ATTEMPT = "manipulation_attempt"
    OTHER = "other"


class ClaimFacts(DomainModel):
    """The classifier's output. It can only move a case towards human review (ADR-0004).

    No field has a default, so an answer that leaves one out is invalid instead of looking like a
    claim with no signals. `classified_claim_type` is `None` when the description fits none of the
    claim types in scope, and an empty list means that nothing was found. `contradictions` are
    short explanations in Spanish for the claims handler.
    """

    classified_claim_type: ClaimType | None
    exclusion_signals: tuple[ExclusionSignal, ...]
    contradictions: tuple[NonBlankStr, ...]
