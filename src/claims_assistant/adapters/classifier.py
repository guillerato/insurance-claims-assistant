"""Reading the policyholder's description: the interface that any LLM classifier follows.

A classifier returns signals, never a decision (ADR-0004). Every failure is a `ClassifierError`, so
the caller can send the claim to human review (ADR-0014).
"""

from typing import Protocol

from claims_assistant.adapters.llm_usage import LlmUsage
from claims_assistant.domain import AccidentStatement, ClaimFacts, ClaimNotification
from claims_assistant.domain.base import DomainModel, NonBlankStr


class Classification(DomainModel):
    """What a classifier found. Only `facts` goes to the rules engine.

    `search_query` is a short query in insurance terms to look for supporting clauses (ADR-0016). It
    is kept out of `ClaimFacts` so that the engine never sees it.
    """

    facts: ClaimFacts
    search_query: NonBlankStr | None
    usage: LlmUsage

    def search_text(self, description: str) -> str:
        """Return the text to search clauses with: the query or, without one, the description."""
        return self.search_query or description


class ClassifierError(Exception):
    """The description could not be read. `usage` is what was spent, if any answer arrived."""

    def __init__(self, message: str, *, usage: LlmUsage | None = None) -> None:
        super().__init__(message)
        self.usage = usage


class ClassifierUnavailable(ClassifierError):  # noqa: N818 (matches PolicyServiceUnavailable)
    """The LLM failed, rejected the request or did not answer in time, or there is no API key."""


class ClassifierInvalidAnswer(ClassifierError):  # noqa: N818 (matches PolicyInvalid)
    """The LLM answered twice, but neither answer was usable."""


class ClassifierRefused(ClassifierError):  # noqa: N818 (matches the other two)
    """The LLM declined to answer. `category` is the reason the API gives, if any."""

    def __init__(self, category: str | None, *, usage: LlmUsage | None = None) -> None:
        super().__init__(f"the LLM refused to answer (category: {category})", usage=usage)
        self.category = category


class Classifier(Protocol):
    """Compares a description with the rest of the claim and says what it found."""

    async def classify(
        self,
        notification: ClaimNotification,
        description: str,
        statement: AccidentStatement | None = None,
    ) -> Classification:
        """Return the signals found, or raise a `ClassifierError`."""
        ...
