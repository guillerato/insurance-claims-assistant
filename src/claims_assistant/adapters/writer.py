"""Writing the justification for the claims handler: the interface that any LLM writer follows.

A writer explains a verdict that the rules already decided (ADR-0004). Every failure is a
`WriterError`, so the caller can send the claim to human review (ADR-0014).
"""

from typing import Literal, Protocol

from claims_assistant.adapters.llm_usage import LlmUsage
from claims_assistant.domain import ClaimType, ClauseId, CoverageTier, Verdict
from claims_assistant.domain.base import DomainModel, IsoDate, NonBlankStrWithoutNul


class JustificationRequest(DomainModel):
    """Everything a writer is told about a case.

    No field accepts free text, so nothing the policyholder wrote can reach the writer, not even by
    mistake. That is why it has clause IDs and not clauses: the writer takes their text from the
    policy wording. A test tries a description in every field.
    """

    verdict: Literal[Verdict.COVERED, Verdict.NOT_COVERED]
    declared_claim_type: ClaimType
    coverage_tier: CoverageTier
    date_of_loss: IsoDate
    valid_from: IsoDate
    valid_to: IsoDate
    deductible_applies: bool
    rule_clause_id: ClauseId
    supporting_ids: tuple[ClauseId, ...]


class Justification(DomainModel):
    """The text, in Spanish. Its citations are not checked yet: see `check_citations`."""

    text: NonBlankStrWithoutNul
    usage: LlmUsage


class WriterError(Exception):
    """There is no justification. `usage` is what was spent, if any answer arrived."""

    def __init__(self, message: str, *, usage: LlmUsage | None = None) -> None:
        super().__init__(message)
        self.usage = usage


class WriterUnavailable(WriterError):  # noqa: N818 (matches ClassifierUnavailable)
    """The LLM failed, rejected the request or did not answer in time, or there is no API key."""


class WriterInvalidAnswer(WriterError):  # noqa: N818 (matches ClassifierInvalidAnswer)
    """The LLM answered twice, but neither answer was usable."""


class WriterRefused(WriterError):  # noqa: N818 (matches ClassifierRefused)
    """The LLM declined to answer. `category` is the reason the API gives, if any."""

    def __init__(self, category: str | None, *, usage: LlmUsage | None = None) -> None:
        super().__init__(f"the LLM refused to answer (category: {category})", usage=usage)
        self.category = category


class JustificationWriter(Protocol):
    """Explains a verdict in Spanish, citing the clauses it is given."""

    async def write(self, request: JustificationRequest) -> Justification:
        """Return the justification, or raise a `WriterError`."""
        ...
