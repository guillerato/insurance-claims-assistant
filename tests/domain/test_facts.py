import pytest
from pydantic import ValidationError

from claims_assistant.domain import ClaimFacts, ClaimType, ExclusionSignal


def facts_data(**overrides: object) -> dict[str, object]:
    data: dict[str, object] = {
        "classified_claim_type": "glass",
        "exclusion_signals": [],
        "contradictions": [],
    }
    return data | overrides


def test_explicit_empty_lists_mean_nothing_was_found() -> None:
    facts = ClaimFacts.model_validate(facts_data())

    assert facts.classified_claim_type is ClaimType.GLASS
    assert facts.exclusion_signals == ()
    assert facts.contradictions == ()


@pytest.mark.parametrize("field", ["classified_claim_type", "exclusion_signals", "contradictions"])
def test_every_field_must_be_stated(field: str) -> None:
    data = {key: value for key, value in facts_data().items() if key != field}

    with pytest.raises(ValidationError) as error:
        ClaimFacts.model_validate(data)

    assert [(e["type"], e["loc"]) for e in error.value.errors()] == [("missing", (field,))]


def test_signals_and_contradictions_are_parsed() -> None:
    facts = ClaimFacts.model_validate(
        facts_data(
            exclusion_signals=["alcohol_or_drugs"],
            contradictions=["La descripción sitúa el accidente en otro día."],
        )
    )

    assert facts.exclusion_signals == (ExclusionSignal.ALCOHOL_OR_DRUGS,)
    assert facts.contradictions == ("La descripción sitúa el accidente en otro día.",)


@pytest.mark.parametrize("signal", ["manipulation_attempt", "outside_territory", "other"])
def test_each_reason_for_review_has_its_own_signal(signal: str) -> None:
    """The claims handler must see which one it was, not just `other` (#9)."""
    facts = ClaimFacts.model_validate(facts_data(exclusion_signals=[signal]))

    assert [str(found) for found in facts.exclusion_signals] == [signal]


def test_classified_type_can_be_none() -> None:
    facts = ClaimFacts.model_validate(facts_data(classified_claim_type=None))

    assert facts.classified_claim_type is None


def test_rejects_unknown_exclusion_signal() -> None:
    with pytest.raises(ValidationError) as error:
        ClaimFacts.model_validate(facts_data(exclusion_signals=["bad_weather"]))

    assert [e["loc"] for e in error.value.errors()] == [("exclusion_signals", 0)]


def test_rejects_confidence_field() -> None:
    with pytest.raises(ValidationError) as error:
        ClaimFacts.model_validate(facts_data(confidence=0.9))

    assert [e["type"] for e in error.value.errors()] == ["extra_forbidden"]
