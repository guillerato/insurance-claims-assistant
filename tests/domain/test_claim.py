from datetime import date

import pytest
from pydantic import ValidationError

from claims_assistant.domain import AccidentStatement, Claim, ClaimNotification, ClaimType


def without(data: dict[str, object], field: str) -> dict[str, object]:
    return {key: value for key, value in data.items() if key != field}


def notification_data(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "policy_id": "POL-TEST",
        "date_of_loss": "2026-05-10",
        "declared_claim_type": "collision",
    }
    return data | overrides


def vehicle_data(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "licence_plate": "1234ZZZ",
        "make_and_model": "Marca Modelo",
        "driver_name": "Persona Inventada",
        "insurer_name": "Aseguradora Ficticia",
        "visible_damage": "Golpe en la aleta delantera",
    }
    return data | overrides


def statement_data(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "accident_date": "2026-05-10",
        "place": "Calle Inventada, 1",
        "vehicle_a": vehicle_data(),
        "vehicle_b": vehicle_data(licence_plate="5678ZZZ"),
    }
    return data | overrides


def claim_data(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "notification": notification_data(),
        "description": "Un coche me golpeó en un cruce.",
        "statement": statement_data(),
    }
    return data | overrides


def test_valid_notification_is_parsed() -> None:
    notification = ClaimNotification.model_validate(notification_data())

    assert notification.policy_id == "POL-TEST"
    assert notification.date_of_loss == date(2026, 5, 10)
    assert notification.declared_claim_type is ClaimType.COLLISION


@pytest.mark.parametrize("field", ["policy_id", "date_of_loss", "declared_claim_type"])
def test_notification_requires_every_field(field: str) -> None:
    with pytest.raises(ValidationError) as error:
        ClaimNotification.model_validate(without(notification_data(), field))

    assert [(e["type"], e["loc"]) for e in error.value.errors()] == [("missing", (field,))]


@pytest.mark.parametrize("value", [0, "0"])
def test_dates_reject_timestamps(value: object) -> None:
    with pytest.raises(ValidationError) as error:
        ClaimNotification.model_validate(notification_data(date_of_loss=value))
    assert [e["loc"] for e in error.value.errors()] == [("date_of_loss",)]

    with pytest.raises(ValidationError) as error:
        AccidentStatement.model_validate(statement_data(accident_date=value))
    assert [e["loc"] for e in error.value.errors()] == [("accident_date",)]


def test_notification_rejects_blank_policy_id() -> None:
    with pytest.raises(ValidationError) as error:
        ClaimNotification.model_validate(notification_data(policy_id="   "))

    assert [e["loc"] for e in error.value.errors()] == [("policy_id",)]


def test_notification_rejects_unknown_claim_type() -> None:
    with pytest.raises(ValidationError) as error:
        ClaimNotification.model_validate(notification_data(declared_claim_type="fire"))

    assert [e["loc"] for e in error.value.errors()] == [("declared_claim_type",)]


def test_valid_collision_claim_is_parsed() -> None:
    claim = Claim.model_validate(claim_data())

    assert claim.statement is not None
    assert claim.statement.vehicle_b.licence_plate == "5678ZZZ"


@pytest.mark.parametrize("data", [without(claim_data(), "statement"), claim_data(statement=None)])
def test_collision_without_statement_is_rejected(data: dict[str, object]) -> None:
    with pytest.raises(ValidationError) as error:
        Claim.model_validate(data)

    assert [e["type"] for e in error.value.errors()] == ["statement_required"]


@pytest.mark.parametrize("claim_type", ["glass", "theft", "hail"])
def test_other_claim_types_do_not_need_a_statement(claim_type: str) -> None:
    notification = notification_data(declared_claim_type=claim_type)

    claim = Claim.model_validate(without(claim_data(notification=notification), "statement"))

    assert claim.statement is None


@pytest.mark.parametrize("claim_type", ["glass", "theft", "hail"])
@pytest.mark.parametrize("accident_date", ["2026-05-10", "2026-05-11"])
def test_statement_on_other_claim_types_is_rejected(claim_type: str, accident_date: str) -> None:
    data = claim_data(
        notification=notification_data(declared_claim_type=claim_type),
        statement=statement_data(accident_date=accident_date),
    )

    with pytest.raises(ValidationError) as error:
        Claim.model_validate(data)

    assert [e["type"] for e in error.value.errors()] == ["statement_not_expected"]


@pytest.mark.parametrize("field", ["accident_date", "place", "vehicle_a", "vehicle_b"])
def test_statement_requires_every_mandatory_field(field: str) -> None:
    with pytest.raises(ValidationError) as error:
        Claim.model_validate(claim_data(statement=without(statement_data(), field)))

    errors = [(e["type"], e["loc"]) for e in error.value.errors()]
    assert errors == [("missing", ("statement", field))]


@pytest.mark.parametrize("vehicle", ["vehicle_a", "vehicle_b"])
@pytest.mark.parametrize(
    "field", ["licence_plate", "make_and_model", "driver_name", "insurer_name", "visible_damage"]
)
def test_statement_requires_every_mandatory_vehicle_field(vehicle: str, field: str) -> None:
    statement = statement_data(**{vehicle: without(vehicle_data(), field)})

    with pytest.raises(ValidationError) as error:
        Claim.model_validate(claim_data(statement=statement))

    errors = [(e["type"], e["loc"]) for e in error.value.errors()]
    assert errors == [("missing", ("statement", vehicle, field))]


def test_statement_remarks_are_optional() -> None:
    remarks = "El otro vehículo no respetó el ceda el paso."

    statement = AccidentStatement.model_validate(
        statement_data(vehicle_a=vehicle_data(remarks=remarks))
    )

    assert statement.vehicle_a.remarks == remarks
    assert statement.vehicle_b.remarks is None


@pytest.mark.parametrize("remarks", ["", "  \n ", None])
def test_blank_remarks_become_none(remarks: str | None) -> None:
    statement = AccidentStatement.model_validate(
        statement_data(vehicle_a=vehicle_data(remarks=remarks))
    )

    assert statement.vehicle_a.remarks is None


def test_statement_rejects_same_plate_for_both_vehicles() -> None:
    with pytest.raises(ValidationError, match="different licence plates"):
        AccidentStatement.model_validate(
            statement_data(vehicle_b=vehicle_data(licence_plate="1234 zzz"))
        )


def test_statement_date_must_match_date_of_loss() -> None:
    with pytest.raises(ValidationError) as error:
        Claim.model_validate(claim_data(statement=statement_data(accident_date="2026-05-11")))

    assert [e["type"] for e in error.value.errors()] == ["statement_date_mismatch"]


def test_blank_description_is_rejected() -> None:
    with pytest.raises(ValidationError) as error:
        Claim.model_validate(claim_data(description=" \n "))

    assert [e["loc"] for e in error.value.errors()] == [("description",)]


def test_unknown_fields_are_rejected() -> None:
    with pytest.raises(ValidationError) as error:
        Claim.model_validate(claim_data(verdict="covered"))

    assert [(e["type"], e["loc"]) for e in error.value.errors()] == [
        ("extra_forbidden", ("verdict",))
    ]
