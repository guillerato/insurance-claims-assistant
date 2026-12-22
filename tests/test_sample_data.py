"""Checks on the sample policies and claims in `data/`.

Nothing here reads today's date: a policy is current or expired relative to a claim's date of loss.
"""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from claims_assistant.domain import Claim, ClaimType, CoverageTier, Policy

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
POLICY_FILES = sorted((DATA_DIR / "policies").glob("*.json"))
CLAIM_FILES = sorted((DATA_DIR / "claims").glob("*.json"))

# Claims that are incomplete on purpose, with the field each one lacks. All others must be valid.
INCOMPLETE_CLAIMS = {"hail-missing-date-of-loss": ("notification", "date_of_loss")}
COMPLETE_CLAIM_FILES = [path for path in CLAIM_FILES if path.stem not in INCOMPLETE_CLAIMS]

OWN_INSURER = "Seguros Valdebruma"
INVENTED_INSURERS = {OWN_INSURER, "Aseguradora Peñarrubla", "Mutua Alborín"}


def load_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def policies() -> dict[str, Policy]:
    loaded = [Policy.model_validate(load_json(path)) for path in POLICY_FILES]
    return {policy.policy_id: policy for policy in loaded}


@pytest.fixture(scope="module")
def claims() -> dict[str, Claim]:
    return {path.stem: Claim.model_validate(load_json(path)) for path in COMPLETE_CLAIM_FILES}


def test_sample_files_exist() -> None:
    """Without this, the parametrized tests below would pass on empty folders."""
    assert POLICY_FILES
    assert COMPLETE_CLAIM_FILES


@pytest.mark.parametrize("path", POLICY_FILES, ids=lambda path: path.stem)
def test_every_policy_file_is_valid(path: Path) -> None:
    policy = Policy.model_validate(load_json(path))

    assert policy.policy_id == path.stem


def test_policies_cover_every_tier_with_and_without_deductible(
    policies: dict[str, Policy],
) -> None:
    combinations = {
        (policy.coverage_tier, policy.deductible_eur is not None) for policy in policies.values()
    }

    assert combinations == {
        (CoverageTier.THIRD_PARTY, False),
        (CoverageTier.EXTENDED_THIRD_PARTY, False),
        (CoverageTier.COMPREHENSIVE, False),
        (CoverageTier.COMPREHENSIVE, True),
    }


@pytest.mark.parametrize("path", COMPLETE_CLAIM_FILES, ids=lambda path: path.stem)
def test_every_complete_claim_file_is_valid(path: Path) -> None:
    Claim.model_validate(load_json(path))


@pytest.mark.parametrize(("name", "field"), INCOMPLETE_CLAIMS.items())
def test_incomplete_claims_fail_on_the_expected_field(name: str, field: tuple[str, ...]) -> None:
    data = load_json(DATA_DIR / "claims" / f"{name}.json")

    with pytest.raises(ValidationError) as error:
        Claim.model_validate(data)

    assert [(e["type"], e["loc"]) for e in error.value.errors()] == [("missing", field)]


def test_at_least_six_claims_cover_every_type(claims: dict[str, Claim]) -> None:
    assert len(claims) >= 6
    assert {claim.notification.declared_claim_type for claim in claims.values()} == set(ClaimType)


def test_only_collisions_carry_a_statement(claims: dict[str, Claim]) -> None:
    for name, claim in claims.items():
        is_collision = claim.notification.declared_claim_type is ClaimType.COLLISION
        assert (claim.statement is not None) == is_collision, name


def test_claims_reference_existing_policies(
    claims: dict[str, Claim], policies: dict[str, Policy]
) -> None:
    assert {claim.notification.policy_id for claim in claims.values()} <= policies.keys()


def test_collision_statements_include_the_insured_vehicle(
    claims: dict[str, Claim], policies: dict[str, Policy]
) -> None:
    for name, claim in claims.items():
        if claim.statement is None:
            continue
        insured_plate = policies[claim.notification.policy_id].vehicle.licence_plate
        insurers = {
            vehicle.licence_plate: vehicle.insurer_name
            for vehicle in (claim.statement.vehicle_a, claim.statement.vehicle_b)
        }
        assert insurers.get(insured_plate) == OWN_INSURER, name


def test_statement_insurers_are_invented(claims: dict[str, Claim]) -> None:
    names = {
        vehicle.insurer_name
        for claim in claims.values()
        if claim.statement is not None
        for vehicle in (claim.statement.vehicle_a, claim.statement.vehicle_b)
    }

    assert names <= INVENTED_INSURERS


def test_only_the_expired_policy_claim_falls_outside_its_validity(
    claims: dict[str, Claim], policies: dict[str, Policy]
) -> None:
    expired = set()
    for name, claim in claims.items():
        policy = policies[claim.notification.policy_id]
        assert claim.notification.date_of_loss >= policy.valid_from, name
        if claim.notification.date_of_loss > policy.valid_to:
            expired.add(name)

    assert expired == {"theft-expired-policy"}
