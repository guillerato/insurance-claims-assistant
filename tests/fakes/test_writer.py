"""The double must behave like a real writer, because other tests rely on it."""

import pytest

from claims_assistant.adapters.writer import (
    Justification,
    JustificationRequest,
    JustificationWriter,
    WriterRefused,
)
from claims_assistant.domain import check_citations
from tests.fakes.classifier import NO_COST
from tests.fakes.writer import FakeJustificationWriter

pytestmark = pytest.mark.anyio

REQUEST = JustificationRequest.model_validate(
    {
        "verdict": "covered",
        "declared_claim_type": "hail",
        "coverage_tier": "comprehensive",
        "date_of_loss": "2026-06-01",
        "valid_from": "2026-01-01",
        "valid_to": "2026-12-31",
        "deductible_applies": False,
        "rule_clause_id": "6.1.1",
        "supporting_ids": ["6.1.2"],
    }
)


async def test_by_default_it_cites_the_rules_clause() -> None:
    fake = FakeJustificationWriter()
    writer: JustificationWriter = fake  # mypy checks here that it follows the interface

    result = await writer.write(REQUEST)

    assert check_citations(result.text, rule_clause_id="6.1.1", supporting_ids=()).passed
    assert fake.calls == [REQUEST]


async def test_returns_the_given_text_or_justification() -> None:
    given = Justification(text="Otra.", usage=NO_COST)

    assert (await FakeJustificationWriter("Sin cita.").write(REQUEST)).text == "Sin cita."
    assert await FakeJustificationWriter(given).write(REQUEST) == given


async def test_raises_the_given_error() -> None:
    with pytest.raises(WriterRefused):
        await FakeJustificationWriter(WriterRefused("bio")).write(REQUEST)
