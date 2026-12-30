"""Keeping each case with its result, steps and cost: the interface that any storage follows."""

from datetime import UTC, datetime
from typing import Annotated, Protocol
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime

from claims_assistant.agent.state import Step
from claims_assistant.domain import TriageResult
from claims_assistant.domain.base import DomainModel


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


class StoredClaim(DomainModel):
    """One case. `claim` is what the policyholder sent, as it came: it may not be a valid `Claim`.

    `received_at` is always in UTC, so its text does not depend on the database's time zone.
    """

    claim_id: UUID
    received_at: Annotated[AwareDatetime, AfterValidator(_to_utc)]
    claim: object
    result: TriageResult
    steps: tuple[Step, ...]


class ClaimRepositoryError(Exception):
    """The storage failed or did not answer in time.

    It names the type of the original error and nothing else, and does not carry that error: its
    message can contain personal data.
    """


class ClaimRepository(Protocol):
    """Every method raises `ClaimRepositoryError` if the storage fails."""

    async def check(self) -> None:
        """Return if cases can be read now. Called before paying for an LLM."""
        ...

    async def save(self, case: StoredClaim) -> None:
        """Store the case whole or not at all. The ID must be new."""
        ...

    async def get(self, claim_id: UUID) -> StoredClaim | None:
        """Return the case as it was saved, or `None` if there is none with this ID."""
        ...
