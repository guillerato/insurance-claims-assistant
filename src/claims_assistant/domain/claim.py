"""What the policyholder sends: notification, description and accident statement."""

from enum import StrEnum
from typing import Annotated, Self

from pydantic import BeforeValidator, model_validator
from pydantic_core import PydanticCustomError

from claims_assistant.domain.base import DomainModel, IsoDate, LicencePlate, NonBlankStr


class ClaimType(StrEnum):
    """Claim types in scope. `COLLISION` is a collision between two vehicles."""

    COLLISION = "collision"
    GLASS = "glass"
    THEFT = "theft"
    HAIL = "hail"


class ClaimNotification(DomainModel):
    """The structured report that opens a claim (declaración de siniestro)."""

    policy_id: NonBlankStr
    date_of_loss: IsoDate
    declared_claim_type: ClaimType


def _blank_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


class StatementVehicle(DomainModel):
    """One of the two vehicles in the accident statement."""

    licence_plate: LicencePlate
    make_and_model: NonBlankStr
    driver_name: NonBlankStr
    insurer_name: NonBlankStr
    visible_damage: NonBlankStr
    # A form can send an empty box, which is the same as no remarks.
    remarks: Annotated[NonBlankStr | None, BeforeValidator(_blank_to_none)] = None


class AccidentStatement(DomainModel):
    """European accident statement (parte amistoso). Either vehicle can be the insured one."""

    accident_date: IsoDate
    place: NonBlankStr
    vehicle_a: StatementVehicle
    vehicle_b: StatementVehicle

    @model_validator(mode="after")
    def _check_vehicles_differ(self) -> Self:
        if self.vehicle_a.licence_plate == self.vehicle_b.licence_plate:
            raise ValueError("the two vehicles must have different licence plates")
        return self


class Claim(DomainModel):
    """A complete claim. A collision must carry a statement and no other claim type may.

    The statement checks raise their own error types, `statement_required`,
    `statement_not_expected` and `statement_date_mismatch`, so callers can tell them apart without
    reading the message.
    """

    notification: ClaimNotification
    description: NonBlankStr
    statement: AccidentStatement | None = None

    @model_validator(mode="after")
    def _check_statement(self) -> Self:
        is_collision = self.notification.declared_claim_type is ClaimType.COLLISION
        if self.statement is None:
            if is_collision:
                raise PydanticCustomError(
                    "statement_required", "an accident statement is required for a collision"
                )
        elif not is_collision:
            raise PydanticCustomError(
                "statement_not_expected", "only a collision can carry an accident statement"
            )
        elif self.statement.accident_date != self.notification.date_of_loss:
            raise PydanticCustomError(
                "statement_date_mismatch",
                "the statement's accident date must match the date of loss",
            )
        return self
