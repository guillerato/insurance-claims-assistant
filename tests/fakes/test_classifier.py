"""The double must behave like a real classifier, because other tests rely on it."""

import pytest

from claims_assistant.adapters.classifier import Classifier, ClassifierRefused
from claims_assistant.domain import ClaimFacts, ClaimNotification, ClaimType
from tests.fakes.classifier import FakeClassifier

pytestmark = pytest.mark.anyio

NOTIFICATION = ClaimNotification.model_validate(
    {"policy_id": "POL-1", "date_of_loss": "2026-06-01", "declared_claim_type": "hail"}
)


async def test_by_default_it_agrees_with_the_notification() -> None:
    fake = FakeClassifier()
    classifier: Classifier = fake  # mypy checks here that it follows the interface

    result = await classifier.classify(NOTIFICATION, "Granizo.")

    assert result.facts.classified_claim_type is ClaimType.HAIL
    assert result.facts.exclusion_signals == ()
    assert fake.calls == [(NOTIFICATION, "Granizo.", None)]


async def test_returns_the_given_facts() -> None:
    facts = ClaimFacts(classified_claim_type=None, exclusion_signals=(), contradictions=("No.",))

    assert (await FakeClassifier(facts).classify(NOTIFICATION, "x")).facts == facts


async def test_raises_the_given_error() -> None:
    with pytest.raises(ClassifierRefused):
        await FakeClassifier(ClassifierRefused("bio")).classify(NOTIFICATION, "x")
