from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from claims_assistant.domain import CoverageTier, Policy, Vehicle


def policy_data(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "policy_id": "POL-TEST",
        "coverage_tier": "comprehensive",
        "deductible_eur": 300,
        "valid_from": "2026-01-01",
        "valid_to": "2026-12-31",
        "vehicle": {"licence_plate": "1234ZZZ", "make": "Marca", "model": "Modelo"},
    }
    return data | overrides


@pytest.mark.parametrize("plate", ["1234ZZZ", "1234 zzz", "1234-ZZZ", " 1234ZZZ "])
def test_valid_plates_are_normalised(plate: str) -> None:
    vehicle = Vehicle.model_validate({"licence_plate": plate, "make": "Marca", "model": "Modelo"})

    assert vehicle.licence_plate == "1234ZZZ"


@pytest.mark.parametrize(
    "plate",
    ["1234ABC", "1234ZZÑ", "1234ZZQ", "123ZZZ", "12345ZZZ", "1234ZZ", "M-1234-ZZ", "ZZZ1234", ""],
)
def test_invalid_plates_are_rejected(plate: str) -> None:
    with pytest.raises(ValidationError) as error:
        Vehicle.model_validate({"licence_plate": plate, "make": "Marca", "model": "Modelo"})

    assert [e["loc"] for e in error.value.errors()] == [("licence_plate",)]


def test_valid_policy_is_parsed() -> None:
    policy = Policy.model_validate(policy_data())

    assert policy.coverage_tier is CoverageTier.COMPREHENSIVE
    assert policy.deductible_eur == Decimal(300)
    assert policy.valid_from == date(2026, 1, 1)
    assert policy.valid_to == date(2026, 12, 31)


def test_policy_rejects_end_before_start() -> None:
    with pytest.raises(ValidationError) as error:
        Policy.model_validate(policy_data(valid_from="2026-01-02", valid_to="2026-01-01"))

    assert ["valid_to" in e["msg"] for e in error.value.errors()] == [True]


@pytest.mark.parametrize("field", ["valid_from", "valid_to"])
def test_validity_rejects_timestamps(field: str) -> None:
    with pytest.raises(ValidationError) as error:
        Policy.model_validate(policy_data(**{field: 1778544000}))

    assert [e["loc"] for e in error.value.errors()] == [(field,)]


def test_policy_accepts_single_day_validity() -> None:
    policy = Policy.model_validate(policy_data(valid_from="2026-01-01", valid_to="2026-01-01"))

    assert policy.valid_from == policy.valid_to


@pytest.mark.parametrize("deductible", [0, -1])
def test_deductible_must_be_positive(deductible: int) -> None:
    with pytest.raises(ValidationError) as error:
        Policy.model_validate(policy_data(deductible_eur=deductible))

    assert [e["loc"] for e in error.value.errors()] == [("deductible_eur",)]


@pytest.mark.parametrize("tier", ["third_party", "extended_third_party"])
def test_deductible_only_on_comprehensive(tier: str) -> None:
    with pytest.raises(ValidationError) as error:
        Policy.model_validate(policy_data(coverage_tier=tier))

    assert ["deductible" in e["msg"] for e in error.value.errors()] == [True]

    policy = Policy.model_validate(policy_data(coverage_tier=tier, deductible_eur=None))
    assert policy.deductible_eur is None


def test_comprehensive_without_deductible_is_valid() -> None:
    policy = Policy.model_validate(policy_data(deductible_eur=None))

    assert policy.deductible_eur is None
