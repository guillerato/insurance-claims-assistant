"""The customer's policy, as the policy service returns it."""

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, model_validator

from claims_assistant.domain.base import DomainModel, IsoDate, LicencePlate, NonBlankStr


class CoverageTier(StrEnum):
    """Level of cover (modalidad). The tier alone decides which covers a policy has."""

    THIRD_PARTY = "third_party"
    EXTENDED_THIRD_PARTY = "extended_third_party"
    COMPREHENSIVE = "comprehensive"


class Vehicle(DomainModel):
    """The insured vehicle."""

    licence_plate: LicencePlate
    make: NonBlankStr
    model: NonBlankStr


class Policy(DomainModel):
    """What a customer bought. `valid_from` and `valid_to` are both inclusive."""

    policy_id: NonBlankStr
    coverage_tier: CoverageTier
    deductible_eur: Annotated[Decimal, Field(gt=0)] | None = None
    valid_from: IsoDate
    valid_to: IsoDate
    vehicle: Vehicle

    @model_validator(mode="after")
    def _check_validity_period(self) -> Self:
        if self.valid_to < self.valid_from:
            raise ValueError("valid_to must not be before valid_from")
        return self

    @model_validator(mode="after")
    def _check_deductible(self) -> Self:
        # The deductible applies only to own damage, which only comprehensive includes.
        if self.deductible_eur is not None and self.coverage_tier is not CoverageTier.COMPREHENSIVE:
            raise ValueError("only a comprehensive policy can have a deductible")
        return self
